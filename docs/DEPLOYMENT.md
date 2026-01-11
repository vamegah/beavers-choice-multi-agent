## **3. docs/DEPLOYMENT.md**

# Beaver's Choice Multi-Agent System Deployment Guide

## Overview

This document provides instructions for deploying the Beaver's Choice Paper Company Multi-Agent System in various environments.

---

## Prerequisites

### Software Requirements

- **Docker** 20.10+
- **Docker Compose** 2.20+
- **Python** 3.11+ (for local development)
- **PostgreSQL** 15+ (or use Docker)
- **Redis** 7+ (or use Docker)
- **Qdrant** 1.6+ (or use Docker)

### Hardware Requirements

- **Development:** 4 CPU cores, 8GB RAM, 20GB storage
- **Staging:** 8 CPU cores, 16GB RAM, 50GB storage
- **Production:** 16+ CPU cores, 32GB+ RAM, 100GB+ storage

---

## Environment Variables

Create a `.env` file with the following variables:

```env
# Application
APP_NAME="Beaver's Choice Paper Company"
APP_ENV=production
DEBUG=false
SECRET_KEY=your-secret-key-here

# Database
DATABASE_URL=postgresql://user:password@postgres:5432/paper_sales
DATABASE_POOL_SIZE=20
DATABASE_MAX_OVERFLOW=40

# Redis
REDIS_URL=redis://redis:6379/0
REDIS_PASSWORD=your-redis-password

# Vector Store
QDRANT_HOST=qdrant
QDRANT_PORT=6333
QDRANT_API_KEY=your-qdrant-api-key

# LLM Services
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=gpt-4
ANTHROPIC_API_KEY=your-anthropic-api-key

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
API_WORKERS=4
API_TIMEOUT=30

# Agent Configuration
AGENT_TIMEOUT=30
MAX_RETRIES=3
AGENT_POOL_SIZE=10

# Security
JWT_SECRET_KEY=your-jwt-secret
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60

# Monitoring
PROMETHEUS_ENABLED=true
LOGGING_LEVEL=INFO
```

---

## Deployment Methods

### Method 1: Docker Compose (Recommended)

1. **Clone Repository**
    ```bash
    git clone https://github.com/beaverschoice/multi-agent-system.git
    cd multi-agent-system
    ```
2. **Configure Environment**
    ```bash
    cp .env.example .env
    # Edit .env with your configuration
    ```
3. **Build and Start**
    ```bash
    docker-compose -f docker/docker-compose.yml up -d --build
    ```
4. **Verify Deployment**
    ```bash
    docker-compose ps
    curl http://localhost:8000/health
    ```

---

### Method 2: Kubernetes (Production)

1. **Install Helm**
    ```bash
    curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3
    chmod 700 get_helm.sh
    ./get_helm.sh
    ```
2. **Deploy with Helm**
    ```bash
    cd helm/
    helm install beavers-choice ./ -f values-production.yaml
    ```
3. **Verify Deployment**
    ```bash
    kubectl get pods
    kubectl get services
    ```

---

### Method 3: Manual Deployment

1. **Install Dependencies**
    ```bash
    sudo apt-get update
    sudo apt-get install -y python3.11 python3.11-venv postgresql redis-server
    curl -s https://qdrant.tech/install.sh | bash
    ```
2. **Set Up Database**
    ```bash
    sudo -u postgres psql -c "CREATE DATABASE paper_sales;"
    sudo -u postgres psql -c "CREATE USER beavers WITH PASSWORD 'secure_password';"
    sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE paper_sales TO beavers;"
    python scripts/setup_database.py
    ```
3. **Install Python Dependencies**
    ```bash
    python3.11 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    pip install -r requirements-production.txt
    ```
4. **Start Services**
    ```bash
    sudo systemctl start redis
    qdrant
    cd src/
    uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
    ```

---

## Database Setup

### Initialize Database

```bash
alembic upgrade head
python scripts/seed_data.py --env production
python scripts/create_indexes.py
```

### Database Backup

```bash
python scripts/backup_database.py --output /backups/database/
python scripts/restore_database.py --file /backups/database/backup_20240115.sql
```

---

## Agent Configuration

### Agent Scaling

Configure the number of agents per type in `config/agent_registry.py`:

```python
AGENT_POOL_CONFIG = {
    'sales': {
        'min_instances': 3,
        'max_instances': 10,
        'scaling_threshold': 0.8  # Scale up at 80% utilization
    },
    'support': {
        'min_instances': 2,
        'max_instances': 5
    },
    # ... other agents
}
```

### Agent Health Checks

Agents automatically register health checks. Monitor with:

```bash
curl http://localhost:8000/api/v1/agents/health
```

---

## Monitoring Setup

### Prometheus Configuration

Add to `prometheus.yml`:

```yaml
scrape_configs:
  - job_name: 'beavers-choice'
    static_configs:
      - targets: ['localhost:8000']
    metrics_path: '/metrics'
```

### Grafana Dashboards

Import dashboard templates from `grafana/dashboards/`:

- Agent Performance Dashboard
- Business Metrics Dashboard
- System Health Dashboard

### Log Aggregation

Configure ELK Stack or similar:

```bash
# Filebeat configuration
filebeat.inputs:
- type: log
  paths:
    - /var/log/beavers-choice/*.log
  json.keys_under_root: true
```

---

## Security Configuration

### SSL/TLS Setup

```bash
openssl req -x509 -newkey rsa:4096 -keyout key.pem -out cert.pem -days 365
# Nginx configuration for SSL
# See docker/nginx/nginx-ssl.conf
```

### Firewall Rules

```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 8000/tcp
sudo ufw enable
```

---

## High Availability Setup

### Load Balancer Configuration

```nginx
upstream beavers_backend {
    least_conn;
    server 10.0.1.1:8000;
    server 10.0.1.2:8000;
    server 10.0.1.3:8000;
}

server {
    listen 80;
    server_name api.beaverschoice.com;
    
    location / {
        proxy_pass http://beavers_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### Database Replication

```sql
-- Primary database
ALTER SYSTEM SET wal_level = replica;
ALTER SYSTEM SET max_wal_senders = 10;
ALTER SYSTEM SET hot_standby = on;

-- Standby database
pg_basebackup -h primary_host -D /var/lib/postgresql/data -U replicator -v -P
```

---

## Disaster Recovery

### Backup Strategy

```bash
# Daily full backup
0 2 * * * /usr/bin/python /app/scripts/full_backup.py

# Hourly incremental backup
0 * * * * /usr/bin/python /app/scripts/incremental_backup.py

# Weekly verification
0 3 * * 0 /usr/bin/python /app/scripts/verify_backup.py
```

### Recovery Procedures

#### Database Recovery

```bash
docker-compose stop app
pg_restore -d paper_sales /backups/latest_backup.dump
docker-compose start app
```

#### State Recovery

```bash
redis-cli --pipe < /backups/redis_state.rdb
qdrant recover --backup /backups/qdrant/
```

---

## Performance Tuning

### Database Tuning

```sql
ALTER SYSTEM SET shared_buffers = '4GB';
ALTER SYSTEM SET effective_cache_size = '12GB';
ALTER SYSTEM SET maintenance_work_mem = '1GB';
ALTER SYSTEM SET checkpoint_completion_target = 0.9;
ALTER SYSTEM SET wal_buffers = '16MB';
```

### Redis Tuning

```redis
maxmemory 8gb
maxmemory-policy allkeys-lru
save 900 1
save 300 10
save 60 10000
```

### Application Tuning

```python
# Gunicorn configuration
workers = 4
worker_class = 'uvicorn.workers.UvicornWorker'
bind = '0.0.0.0:8000'
timeout = 30
keepalive = 5
```

---

## Maintenance Procedures

### Regular Maintenance

```bash
# Weekly database vacuum
python scripts/maintain_database.py --vacuum

# Monthly index optimization
python scripts/optimize_indexes.py

# Quarterly data archival
python scripts/archive_old_data.py --older-than 90
```

### Update Procedures

```bash
# 1. Backup current state
python scripts/full_backup.py

# 2. Pull latest code
git pull origin main

# 3. Update dependencies
pip install -r requirements.txt --upgrade

# 4. Run migrations
alembic upgrade head

# 5. Restart services
docker-compose restart
```

---

## Troubleshooting

### Common Issues

1. **Database Connection Issues**
    ```bash
    sudo systemctl status postgresql
    psql -h localhost -U beavers -d paper_sales
    netstat -an | grep 5432
    ```
2. **Redis Connection Issues**
    ```bash
    redis-cli ping
    redis-cli info memory
    redis-cli info clients
    ```
3. **Agent Health Issues**
    ```bash
    tail -f /var/log/beavers-choice/agent.log
    python scripts/restart_agents.py --unhealthy-only
    ```

### Debug Mode

Enable debug mode temporarily:

```bash
export DEBUG=true
export LOGGING_LEVEL=DEBUG
docker-compose restart app
```

---

## Support

For deployment assistance, contact:

- **System Administrators:** sysadmin@beaverschoice.com
- **Development Team:** devops@beaverschoice.com
- **Emergency Support:** +1-800-555-HELP

---

*Documentation updated: January 1, 2026*
