# Multi-stage Dockerfile for Beaver's Choice Paper Company MAS

# ============================================================================
# Stage 1: Base - Common dependencies
# ============================================================================
FROM python:3.14-slim as base

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    curl \
    wget \
    git \
    postgresql-client \
    libpq-dev \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Create app directory and user
RUN useradd -m -u 1000 agentuser && \
    mkdir -p /app && chown agentuser:agentuser /app

WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Switch to non-root user
USER agentuser

# Copy dependency files
COPY --chown=agentuser:agentuser pyproject.toml requirements.txt ./

# ============================================================================
# Stage 2: Development - For local development
# ============================================================================
FROM base as development

# Install dependencies including dev packages
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir pytest pytest-asyncio black isort flake8 mypy

# Copy application code
COPY --chown=agentuser:agentuser src/ ./src/
COPY --chown=agentuser:agentuser tests/ ./tests/
COPY --chown=agentuser:agentuser scripts/ ./scripts/
COPY --chown=agentuser:agentuser data/ ./data/
COPY --chown=agentuser:agentuser docker/ ./docker/

# Create necessary directories
RUN mkdir -p /app/logs /app/data/backups /app/data/embeddings && \
    chmod +x /app/scripts/development/*.sh

# Expose port
EXPOSE 8000

# Development command (hot reload)
CMD ["uvicorn", "src.api.core.app:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ============================================================================
# Stage 3: Builder - For building production dependencies
# ============================================================================
FROM base as builder

# Install build dependencies
RUN pip install --upgrade pip && \
    pip install --no-cache-dir poetry

# Copy dependency files
COPY --chown=agentuser:agentuser pyproject.toml poetry.lock ./

# Install production dependencies
RUN poetry config virtualenvs.create false && \
    poetry install --no-dev --no-interaction --no-ansi

# ============================================================================
# Stage 4: Production - Minimal production image
# ============================================================================
FROM python:3.14-slim as production

# Install runtime dependencies only
RUN apt-get update && apt-get install -y \
    curl \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Create app directory and user
RUN useradd -m -u 1000 agentuser && \
    mkdir -p /app && chown agentuser:agentuser /app

WORKDIR /app

# Copy Python dependencies from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    PATH="/home/agentuser/.local/bin:${PATH}"

# Switch to non-root user
USER agentuser

# Copy application code
COPY --chown=agentuser:agentuser src/ ./src/
COPY --chown=agentuser:agentuser scripts/ ./scripts/
COPY --chown=agentuser:agentuser data/ ./data/

# Create necessary directories
RUN mkdir -p /app/logs /app/data/backups /app/data/embeddings && \
    chmod +x /app/scripts/deployment/*.sh

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Expose port
EXPOSE 8000

# Production command (with Gunicorn)
CMD ["gunicorn", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "4", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "--timeout", "120", \
     "--keep-alive", "5", \
     "--max-requests", "1000", \
     "--max-requests-jitter", "50", \
     "src.api.core.app:app"]

# ============================================================================
# Stage 5: Test - For CI/CD pipeline
# ============================================================================
FROM development as test

# Install additional test dependencies
RUN pip install --no-cache-dir \
    pytest-cov \
    pytest-xdist \
    pytest-benchmark \
    pytest-mock

# Copy all files for testing
COPY --chown=agentuser:agentuser . .

# Run tests
CMD ["pytest", "tests/", "-v", "--cov=src", "--cov-report=term-missing", "--cov-report=html"]

# ============================================================================
# Stage 6: Documentation - For building documentation
# ============================================================================
FROM base as documentation

# Install documentation dependencies
RUN pip install --no-cache-dir \
    mkdocs \
    mkdocs-material \
    mkdocstrings[python]

# Copy documentation files
COPY --chown=agentuser:agentuser docs/ ./docs/
COPY --chown=agentuser:agentuser mkdocs.yml ./

# Build documentation
CMD ["mkdocs", "build", "--site-dir", "/app/site"]

# ============================================================================
# Labels
# ============================================================================
LABEL org.label-schema.name="Beaver's Choice Paper Company MAS" \
      org.label-schema.description="Multi-Agent System for paper company sales team" \
      org.label-schema.version="1.0.0" \
      org.label-schema.vcs-url="https://github.com/beavers-choice/paper-company-mas" \
      org.label-schema.docker.cmd="docker-compose up -d" \
      org.label-schema.schema-version="1.0" \
      maintainer="engineering@beavers-choice.com"