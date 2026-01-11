# Makefile
.PHONY: help build dev prod up down logs clean test migrate seed

# Default target
help:
	@echo "Beaver's Choice Paper Company Multi-Agent System"
	@echo ""
	@echo "Available commands:"
	@echo "  make build-dev    - Build development images"
	@echo "  make build-prod   - Build production images"
	@echo "  make dev          - Start development environment"
	@echo "  make prod         - Start production environment"
	@echo "  make down-dev     - Stop development environment"
	@echo "  make down-prod    - Stop production environment"
	@echo "  make logs-dev     - View development logs"
	@echo "  make logs-prod    - View production logs"
	@echo "  make clean        - Remove all containers and volumes"
	@echo "  make test         - Run tests in development"
	@echo "  make migrate      - Run database migrations"
	@echo "  make seed         - Seed development data"
	@echo "  make backup       - Create database backup"
	@echo "  make restore      - Restore from backup"

# Development environment
build-dev:
	docker-compose -f docker/development/docker-compose.dev.yml build

dev: build-dev
	docker-compose -f docker/development/docker-compose.dev.yml up -d

down-dev:
	docker-compose -f docker/development/docker-compose.dev.yml down

logs-dev:
	docker-compose -f docker/development/docker-compose.dev.yml logs -f

# Production environment
build-prod:
	docker-compose -f docker/production/docker-compose.prod.yml build

prod: build-prod
	docker-compose -f docker/production/docker-compose.prod.yml up -d

down-prod:
	docker-compose -f docker/production/docker-compose.prod.yml down

logs-prod:
	docker-compose -f docker/production/docker-compose.prod.yml logs -f

# Testing
test:
	docker-compose -f docker/development/docker-compose.dev.yml exec app \
		pytest tests/ -v --cov=src --cov-report=html

# Database operations
migrate:
	docker-compose -f docker/development/docker-compose.dev.yml exec app \
		python -m alembic upgrade head

seed:
	docker-compose -f docker/development/docker-compose.dev.yml exec app \
		python scripts/development/seed_dev_data.py

backup:
	docker-compose -f docker/production/docker-compose.prod.yml exec postgres \
		pg_dump -U ${POSTGRES_USER} ${POSTGRES_DB} > backup_$(date +%Y%m%d_%H%M%S).sql

restore:
	@read -p "Enter backup filename: " filename; \
	docker-compose -f docker/production/docker-compose.prod.yml exec -T postgres \
		psql -U ${POSTGRES_USER} ${POSTGRES_DB} < $$filename

# Maintenance
clean:
	docker-compose -f docker/development/docker-compose.dev.yml down -v
	docker-compose -f docker/production/docker-compose.prod.yml down -v
	docker system prune -f

# Monitoring
monitor:
	@echo "Opening monitoring tools..."
	@echo "Grafana: http://localhost:3000 (admin:${GRAFANA_PASSWORD})"
	@echo "Prometheus: http://localhost:9090"
	@echo "Jaeger: http://localhost:16686"
	@echo "pgAdmin: http://localhost:5050"
	@echo "Redis Commander: http://localhost:8081"

# Health check
health:
	@echo "Checking system health..."
	@curl -f http://localhost:8000/health && echo "App: Healthy" || echo "App: Unhealthy"
	@docker-compose -f docker/development/docker-compose.dev.yml ps