# The Beaver's Choice Paper Company Sales Team - Multi-Agent System

![Beaver's Choice](https://img.shields.io/badge/Multi--Agent-System-blue)
![Python](https://img.shields.io/badge/Python-3.11+-green)
![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-teal)
![License](https://img.shields.io/badge/License-MIT-yellow)

An enterprise-grade multi-agent system for The Beaver's Choice Paper Company sales team, implementing intelligent coordination between specialized agents for sales, inventory, pricing, and customer support.

## 🚀 Features

- **Multi-Agent Architecture**: Specialized agents for sales, inventory, pricing, logistics, and support
- **Intelligent Routing**: AI-powered request routing to appropriate agents
- **State Management**: Distributed state coordination with conflict resolution
- **Workflow Orchestration**: Complex business process orchestration
- **Multi-Agent RAG**: Specialized knowledge retrieval and synthesis
- **Enterprise Ready**: Production-grade monitoring, logging, and deployment

## 📋 Prerequisites

- Python 3.11+
- Docker & Docker Compose
- Redis 7.0+
- PostgreSQL 15+
- Qdrant Vector Database

## 🛠️ Quick Start

### Development Setup

1. **Clone the repository**
    ```bash
    git clone https://github.com/beavers-choice/paper-company-mas.git
    cd paper-company-mas
    ```

2. **Set up environment**
    ```bash
    cp .env.example .env
    # Edit .env with your configuration
    ```

3. **Start with Docker**
    ```bash
    docker-compose up -d
    ```

    **Or run locally**
    ```bash
    # Install dependencies
    pip install -r requirements.txt

    # Run migrations and seed data
    python scripts/development/setup_environment.sh

    # Start the application
    python -m src.main
    ```

## 📚 Documentation

- [System Architecture](#)
- [Agent Roles](#)
- [API Documentation](#)
- [Deployment Guide](#)

## 🏗️ Project Structure

```
beavers-choice-paper-company/
├── src/                    # Source code
│   ├── agents/            # Agent implementations
│   ├── orchestration/     # Workflow orchestration
│   ├── routing/           # Intelligent routing
│   ├── state_management/  # Distributed state
│   ├── rag/               # Multi-agent RAG
│   └── api/               # REST API
├── tests/                 # Test suites
├── docker/                # Docker configurations
└── scripts/               # Utility scripts
```

## 🤖 Available Agents

| Agent           | Purpose              | Capabilities                                 |
|-----------------|---------------------|----------------------------------------------|
| Sales Agent     | Handle sales inquiries | Product recommendations, quote generation    |
| Inventory Agent | Manage stock levels    | Stock checking, reorder suggestions          |
| Pricing Agent   | Dynamic pricing        | Discount calculation, price optimization     |
| Customer Agent  | Customer support       | Issue resolution, account management         |
| Logistics Agent | Order fulfillment      | Shipping coordination, delivery tracking     |
| RAG Agents      | Knowledge retrieval    | Product info, policies, market data          |

## 🔧 Configuration

Configure the system via environment variables or `config.yaml`:

```bash
# Core Settings
OPENAI_API_KEY=your-key-here
DATABASE_URL=postgresql://user:pass@localhost:5432/paper_sales
REDIS_URL=redis://localhost:6379/0

# Agent Configuration
AGENT_TIMEOUT=30
MAX_RETRIES=3
ROUTING_THRESHOLD=0.7
```

## 🧪 Testing

Run the test suite:

```bash
# Run all tests
pytest

# Run specific test categories
pytest tests/unit/
pytest tests/integration/
pytest tests/e2e/

# With coverage
pytest --cov=src tests/
```

## 🐳 Docker Deployment

Build and run the entire stack:

```bash
# Build images
docker-compose build

# Start services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

## 🌐 API Access

Once running, access:

- **API:** http://localhost:8000
- **API Docs:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health
- **Metrics:** http://localhost:8000/metrics

## 📊 Monitoring

The system includes comprehensive monitoring:

- **Metrics:** Prometheus metrics endpoint
- **Logging:** Structured JSON logs
- **Tracing:** Distributed tracing with OpenTelemetry
- **Health Checks:** Liveness and readiness probes

## 🔄 Development Workflow

Set up pre-commit hooks

```bash
pre-commit install
```

Run linting

```bash
black src/ tests/
isort src/ tests/
flake8 src/ tests/
mypy src/
```

Run tests before commit

```bash
pytest tests/unit/
```

## 🚨 Emergency Procedures

**Database Recovery**
```bash
python scripts/maintenance/backup_restore.py --restore latest
```

**State Recovery**
```bash
python scripts/maintenance/validate_data.py --fix-state
```

**Agent Reset**
```bash
curl -X POST http://localhost:8000/api/v1/admin/agents/reset
```

## 📈 Scaling

**Horizontal Scaling**
```yaml
# docker-compose.yml
services:
  agent-worker:
     scale: 3
     deploy:
        replicas: 3
```

**Load Balancing**
```yaml
# docker/nginx/nginx.conf
upstream agent_cluster {
     least_conn;
     server agent1:8000;
     server agent2:8000;
     server agent3:8000;
}
```

## 🤝 Contributing

- Fork the repository
- Create a feature branch
- Make your changes
- Add tests
- Run test suite
- Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

- **Issues:** GitHub Issues
- **Discussions:** GitHub Discussions
- **Email:** support@beavers-choice.com

## 🙏 Acknowledgments

- Based on Multi-Agent Systems course materials
- Inspired by real-world paper manufacturing challenges
- Built with FastAPI, LangChain, and modern Python

> "Smooth operations from pulp to profit"
