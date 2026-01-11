#!/bin/bash

# Beaver's Choice Paper Company - Deployment Script
# This script deploys the multi-agent system to production

set -e

echo "================================================"
echo " Beaver's Choice Paper Company - Deployment"
echo " Multi-Agent System Production Deployment"
echo "================================================"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[✓]${NC} $1"
}

print_info() {
    echo -e "${BLUE}[i]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

print_error() {
    echo -e "${RED}[✗]${NC} $1"
}

# Configuration
ENVIRONMENT=${ENVIRONMENT:-"production"}
DEPLOYMENT_ID=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="data/backups/deployment_${DEPLOYMENT_ID}"
LOG_FILE="data/logs/system_logs/deployment_${DEPLOYMENT_ID}.log"

# Create backup directory
mkdir -p "$BACKUP_DIR"
mkdir -p "$(dirname "$LOG_FILE")"

# Function to log deployment actions
log_deployment() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

# Function to validate environment
validate_environment() {
    log_deployment "Validating environment..."
    
    # Check required environment variables
    local required_vars=(
        "DATABASE_URL"
        "REDIS_URL"
        "OPENAI_API_KEY"
        "QDRANT_HOST"
    )
    
    for var in "${required_vars[@]}"; do
        if [ -z "${!var}" ]; then
            print_error "Required environment variable $var is not set"
            return 1
        fi
    done
    
    # Check Python version
    PYTHON_VERSION=$(python3 --version 2>&1)
    if [[ ! "$PYTHON_VERSION" =~ "Python 3.10" ]] && [[ ! "$PYTHON_VERSION" =~ "Python 3.11" ]]; then
        print_warning "Python 3.10+ is recommended. Found: $PYTHON_VERSION"
    fi
    
    # Check disk space
    DISK_SPACE=$(df -h . | awk 'NR==2 {print $4}')
    log_deployment "Available disk space: $DISK_SPACE"
    
    print_status "Environment validation passed"
}

# Function to backup current state
backup_current_state() {
    log_deployment "Backing up current state..."
    
    # Backup database
    if command -v pg_dump &> /dev/null && [[ "$DATABASE_URL" == postgresql* ]]; then
        log_deployment "Backing up PostgreSQL database..."
        pg_dump "$DATABASE_URL" > "$BACKUP_DIR/database_backup.sql" 2>/dev/null || true
    fi
    
    # Backup configuration
    log_deployment "Backing up configuration files..."
    cp -r config/ "$BACKUP_DIR/config_backup/" 2>/dev/null || true
    cp .env "$BACKUP_DIR/" 2>/dev/null || true
    
    # Backup knowledge base
    log_deployment "Backing up knowledge base..."
    cp -r data/knowledge_base/ "$BACKUP_DIR/knowledge_base_backup/" 2>/dev/null || true
    
    print_status "Backup completed: $BACKUP_DIR"
}

# Function to stop services
stop_services() {
    log_deployment "Stopping existing services..."
    
    # Stop using docker-compose if exists
    if [ -f "docker-compose.yml" ]; then
        docker-compose down --timeout 30 || true
    fi
    
    # Stop any remaining processes
    pkill -f "uvicorn" || true
    pkill -f "celery" || true
    
    # Wait for services to stop
    sleep 5
    
    print_status "Services stopped"
}

# Function to update code
update_code() {
    log_deployment "Updating code..."
    
    # Pull latest code (if using git)
    if [ -d ".git" ]; then
        git pull origin main || {
            print_error "Failed to pull latest code"
            return 1
        }
    fi
    
    # Install/update dependencies
    log_deployment "Installing dependencies..."
    pip install --upgrade pip
    pip install -r requirements.txt
    
    if [ -f "requirements-production.txt" ]; then
        pip install -r requirements-production.txt
    fi
    
    print_status "Code updated"
}

# Function to run migrations
run_migrations() {
    log_deployment "Running database migrations..."
    
    if command -v alembic &> /dev/null; then
        alembic upgrade head || {
            print_error "Database migration failed"
            return 1
        }
    else
        log_deployment "Alembic not found, checking for manual migrations..."
        if [ -f "scripts/deployment/migrate_database.py" ]; then
            python scripts/deployment/migrate_database.py || {
                print_error "Manual migration failed"
                return 1
            }
        fi
    fi
    
    print_status "Migrations completed"
}

# Function to start services
start_services() {
    log_deployment "Starting services..."
    
    # Start using docker-compose for production
    if [ -f "docker/production/docker-compose.prod.yml" ]; then
        log_deployment "Starting with Docker Compose..."
        docker-compose -f docker/production/docker-compose.prod.yml up -d
        
        # Wait for services to be healthy
        log_deployment "Waiting for services to be healthy..."
        sleep 15
        
        # Check service health
        if ! curl -s http://localhost:8000/health > /dev/null; then
            print_error "Application health check failed"
            return 1
        fi
    else
        # Start services directly
        log_deployment "Starting application server..."
        nohup uvicorn src.api.core.app:app \
            --host 0.0.0.0 \
            --port 8000 \
            --workers 4 \
            --log-level info \
            --access-log \
            > "data/logs/system_logs/app_${DEPLOYMENT_ID}.log" 2>&1 &
        
        sleep 10
        
        # Check if app is running
        if ! curl -s http://localhost:8000/health > /dev/null; then
            print_error "Application failed to start"
            return 1
        fi
    fi
    
    print_status "Services started successfully"
}

# Function to run health checks
run_health_checks() {
    log_deployment "Running health checks..."
    
    local checks_passed=0
    local total_checks=0
    
    # Check application health
    ((total_checks++))
    if curl -s http://localhost:8000/health | grep -q "healthy"; then
        ((checks_passed++))
        print_status "Application: Healthy"
    else
        print_error "Application: Unhealthy"
    fi
    
    # Check database connection
    ((total_checks++))
    if python -c "
import sys
sys.path.insert(0, 'src')
from src.database.core.database import test_connection
test_connection()
" > /dev/null 2>&1; then
        ((checks_passed++))
        print_status "Database: Connected"
    else
        print_error "Database: Connection failed"
    fi
    
    # Check Redis connection
    ((total_checks++))
    if python -c "
import redis
import os
r = redis.from_url(os.getenv('REDIS_URL', 'redis://localhost:6379'))
r.ping()
" > /dev/null 2>&1; then
        ((checks_passed++))
        print_status "Redis: Connected"
    else
        print_error "Redis: Connection failed"
    fi
    
    # Check vector store
    ((total_checks++))
    if python -c "
import sys
sys.path.insert(0, 'src')
from src.rag.store.vector_store import VectorStore
import asyncio
store = VectorStore()
asyncio.run(store.test_connection())
" > /dev/null 2>&1; then
        ((checks_passed++))
        print_status "Vector Store: Connected"
    else
        print_error "Vector Store: Connection failed"
    fi
    
    if [ "$checks_passed" -eq "$total_checks" ]; then
        print_status "All health checks passed ($checks_passed/$total_checks)"
        return 0
    else
        print_error "Health checks failed ($checks_passed/$total_checks)"
        return 1
    fi
}

# Function to run smoke tests
run_smoke_tests() {
    log_deployment "Running smoke tests..."
    
    if [ -f "scripts/deployment/smoke_tests.py" ]; then
        python scripts/deployment/smoke_tests.py
        if [ $? -eq 0 ]; then
            print_status "Smoke tests passed"
        else
            print_error "Smoke tests failed"
            return 1
        fi
    else
        log_deployment "No smoke tests configured"
    fi
}

# Function to rollback if deployment fails
rollback() {
    log_deployment "Rolling back deployment..."
    
    # Stop new services
    stop_services
    
    # Restore from backup
    log_deployment "Restoring from backup..."
    
    if [ -f "$BACKUP_DIR/database_backup.sql" ] && [[ "$DATABASE_URL" == postgresql* ]]; then
        psql "$DATABASE_URL" < "$BACKUP_DIR/database_backup.sql" || true
    fi
    
    if [ -d "$BACKUP_DIR/config_backup" ]; then
        cp -r "$BACKUP_DIR/config_backup/" config/ || true
    fi
    
    # Start old services
    log_deployment "Starting previous version..."
    # Add rollback start commands here
    
    print_warning "Rollback completed"
}

# Main deployment process
main() {
    log_deployment "Starting deployment to $ENVIRONMENT environment"
    
    # Step 1: Validate environment
    if ! validate_environment; then
        print_error "Environment validation failed"
        exit 1
    fi
    
    # Step 2: Backup current state
    backup_current_state
    
    # Step 3: Stop services
    stop_services
    
    # Step 4: Update code
    if ! update_code; then
        print_error "Code update failed"
        rollback
        exit 1
    fi
    
    # Step 5: Run migrations
    if ! run_migrations; then
        print_error "Migration failed"
        rollback
        exit 1
    fi
    
    # Step 6: Start services
    if ! start_services; then
        print_error "Service startup failed"
        rollback
        exit 1
    fi
    
    # Step 7: Run health checks
    if ! run_health_checks; then
        print_error "Health checks failed"
        rollback
        exit 1
    fi
    
    # Step 8: Run smoke tests
    if ! run_smoke_tests; then
        print_error "Smoke tests failed"
        rollback
        exit 1
    fi
    
    # Deployment successful
    log_deployment "Deployment completed successfully!"
    
    print_status "================================================"
    print_status "Deployment Summary:"
    print_status "• Environment: $ENVIRONMENT"
    print_status "• Deployment ID: $DEPLOYMENT_ID"
    print_status "• Backup Location: $BACKUP_DIR"
    print_status "• Log File: $LOG_FILE"
    print_status "• Application URL: http://localhost:8000"
    print_status "• Health Check: http://localhost:8000/health"
    print_status "================================================"
    
    # Send deployment notification (optional)
    if [ -n "$SLACK_WEBHOOK_URL" ]; then
        curl -X POST -H 'Content-type: application/json' \
            --data "{\"text\":\"✅ Deployment successful to $ENVIRONMENT\\nDeployment ID: $DEPLOYMENT_ID\\nTime: $(date)\"}" \
            "$SLACK_WEBHOOK_URL" > /dev/null 2>&1 || true
    fi
}

# Execute main function
main "$@"
