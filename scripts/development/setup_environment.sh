#!/bin/bash

# Beaver's Choice Paper Company - Environment Setup Script
# This script sets up the development environment for the multi-agent system

set -e

echo "================================================"
echo " Beaver's Choice Paper Company - Setup"
echo " Multi-Agent System Development Environment"
echo "================================================"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[✓]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

print_error() {
    echo -e "${RED}[✗]${NC} $1"
}

# Check if running as root
if [ "$EUID" -eq 0 ]; then 
    print_warning "Running as root is not recommended. Consider using a virtual environment."
fi

# Check Python version
echo "Checking Python version..."
PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2)
PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d. -f1)
PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d. -f2)

if [ "$PYTHON_MAJOR" -lt 3 ] || ([ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 10 ]); then
    print_error "Python 3.10 or higher is required. Found: $PYTHON_VERSION"
    exit 1
fi
print_status "Python $PYTHON_VERSION detected"

# Create virtual environment
echo "Setting up virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    print_status "Virtual environment created"
else
    print_status "Virtual environment already exists"
fi

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip
print_status "pip upgraded"

# Install requirements
echo "Installing requirements..."
if [ -f "requirements.txt" ]; then
    pip install -r requirements.txt
    print_status "Requirements installed"
else
    print_error "requirements.txt not found"
    exit 1
fi

# Install development dependencies
echo "Installing development dependencies..."
if [ -f "requirements-dev.txt" ]; then
    pip install -r requirements-dev.txt
    print_status "Development dependencies installed"
fi

# Create .env file from example
echo "Setting up environment variables..."
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    cp .env.example .env
    print_warning "Created .env file from example. Please update with your actual values."
    print_warning "Important: Set your OpenAI API key in .env file"
else
    print_status ".env file already exists"
fi

# Create necessary directories
echo "Creating data directories..."
mkdir -p data/knowledge_base/products
mkdir -p data/knowledge_base/customers
mkdir -p data/knowledge_base/pricing
mkdir -p data/knowledge_base/policies
mkdir -p data/embeddings
mkdir -p data/logs/agent_logs
mkdir -p data/logs/audit_logs
mkdir -p data/logs/system_logs
mkdir -p data/backups
print_status "Data directories created"

# Initialize git hooks if .git exists
if [ -d ".git" ]; then
    echo "Setting up git hooks..."
    cp -n scripts/git_hooks/pre-commit .git/hooks/ 2>/dev/null || true
    chmod +x .git/hooks/pre-commit 2>/dev/null || true
    print_status "Git hooks configured"
fi

# Run database migrations if Alembic is configured
if [ -f "alembic.ini" ]; then
    echo "Running database migrations..."
    alembic upgrade head
    print_status "Database migrations completed"
fi

# Test the setup
echo "Testing the setup..."
python -c "import sys; print(f'Python path: {sys.executable}')"
python -c "import pkg_resources; reqs = pkg_resources.working_set; print(f'Installed packages: {len(reqs)}')"

print_status "================================================"
print_status "Setup completed successfully!"
print_status ""
print_status "Next steps:"
print_status "1. Update your .env file with API keys and configurations"
print_status "2. Run './scripts/development/seed_dev_data.py' to seed sample data"
print_status "3. Run './scripts/development/run_dev.sh' to start the development server"
print_status "4. Visit http://localhost:8000/docs for API documentation"
print_status "================================================"

# Deactivate virtual environment
deactivate
