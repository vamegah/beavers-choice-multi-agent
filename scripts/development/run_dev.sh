#!/bin/bash

# Beaver's Choice Paper Company - Development Server Runner
# This script starts all services for development environment

set -e

echo "================================================"
echo " Beaver's Choice Paper Company - Development"
echo " Starting Multi-Agent System"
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

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    print_error "Virtual environment not found. Run setup_environment.sh first."
    exit 1
fi

# Activate virtual environment
source venv/bin/activate

# Function to check if a port is in use
check_port() {
    local port=$1
    local service=$2
    if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null ; then
        print_warning "$service is already running on port $port"
        return 1
    fi
    return 0
}

# Function to start a service with error handling
start_service() {
    local name=$1
    local command=$2
    local log_file=$3
    
    print_info "Starting $name..."
    if [ -n "$log_file" ]; then
        eval "$command" >> "$log_file" 2>&1 &
    else
        eval "$command" &
    fi
    
    local pid=$!
    echo $pid > "/tmp/beavers_choice_$name.pid"
    print_status "$name started (PID: $pid)"
}

# Stop any existing services
echo "Cleaning up existing processes..."
for service in fastapi redis qdrant postgres; do
    if [ -f "/tmp/beavers_choice_$service.pid" ]; then
        kill $(cat "/tmp/beavers_choice_$service.pid") 2>/dev/null || true
        rm "/tmp/beavers_choice_$service.pid" 2>/dev/null || true
    fi
done

# Start services based on configuration
USE_DOCKER=${USE_DOCKER:-false}

if [ "$USE_DOCKER" = "true" ]; then
    print_info "Starting services using Docker Compose..."
    docker-compose -f docker/development/docker-compose.dev.yml up -d
    sleep 10  # Wait for services to start
else
    # Check and start Redis
    if check_port 6379 "Redis"; then
        start_service "redis" "redis-server" "data/logs/system_logs/redis.log"
        sleep 2
    fi
    
    # Check and start Qdrant
    if check_port 6333 "Qdrant"; then
        start_service "qdrant" "docker run -p 6333:6333 -p 6334:6334 -v ./data/qdrant_storage:/qdrant/storage qdrant/qdrant" "data/logs/system_logs/qdrant.log"
        sleep 3
    fi
    
    # Check PostgreSQL (optional)
    if check_port 5432 "PostgreSQL"; then
        print_info "PostgreSQL not started. Using SQLite for development."
    fi
fi

# Create log directory if it doesn't exist
mkdir -p data/logs/system_logs

# Start the FastAPI application
print_info "Starting FastAPI application..."
if check_port 8000 "FastAPI"; then
    # Export environment variables
    export PYTHONPATH="$PWD/src:$PYTHONPATH"
    export ENVIRONMENT="development"
    
    # Start Uvicorn with auto-reload
    start_service "fastapi" "uvicorn src.api.core.app:app --host 0.0.0.0 --port 8000 --reload" "data/logs/system_logs/fastapi.log"
    
    # Wait for app to start
    sleep 5
    
    # Check if app is running
    if curl -s http://localhost:8000/health > /dev/null; then
        print_status "FastAPI application is running"
    else
        print_warning "FastAPI application might not be fully started yet"
    fi
fi

# Start monitoring dashboard if enabled
if [ "$ENABLE_MONITORING" = "true" ]; then
    print_info "Starting monitoring dashboard..."
    start_service "monitoring" "python scripts/monitoring/dashboard.py" "data/logs/system_logs/monitoring.log"
fi

print_status "================================================"
print_status "All services started successfully!"
print_status ""
print_status "Services running:"
print_status "• FastAPI: http://localhost:8000"
print_status "• API Docs: http://localhost:8000/docs"
print_status "• Redis: localhost:6379"
print_status "• Qdrant: localhost:6333"
print_status ""
print_status "Log files:"
print_status "• Application: data/logs/system_logs/fastapi.log"
print_status "• System: data/logs/system_logs/"
print_status ""
print_status "To stop all services, run: ./scripts/development/stop_dev.sh"
print_status "================================================"

# Keep script running if requested
if [ "$DAEMON_MODE" = "true" ]; then
    print_info "Running in daemon mode. Press Ctrl+C to stop."
    trap 'cleanup' INT TERM
    while true; do
        sleep 3600
    done
fi
