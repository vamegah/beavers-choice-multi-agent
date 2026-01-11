#!/bin/bash
# docker/app/entrypoint.sh
set -e

echo "Starting Beaver's Choice Paper Company Multi-Agent System..."

# Wait for database if needed
if [ "$WAIT_FOR_DB" = "true" ]; then
    echo "Waiting for database to be ready..."
    while ! nc -z $DB_HOST $DB_PORT; do
        sleep 1
    done
    echo "Database is ready!"
fi

# Wait for Redis if needed
if [ "$WAIT_FOR_REDIS" = "true" ]; then
    echo "Waiting for Redis to be ready..."
    while ! nc -z $REDIS_HOST $REDIS_PORT; do
        sleep 1
    done
    echo "Redis is ready!"
fi

# Wait for Qdrant if needed
if [ "$WAIT_FOR_QDRANT" = "true" ]; then
    echo "Waiting for Qdrant to be ready..."
    while ! nc -z $QDRANT_HOST $QDRANT_PORT; do
        sleep 1
    done
    echo "Qdrant is ready!"
fi

# Run database migrations if needed
if [ "$RUN_MIGRATIONS" = "true" ]; then
    echo "Running database migrations..."
    python -m alembic upgrade head
fi

# Seed initial data if needed
if [ "$SEED_DATA" = "true" ]; then
    echo "Seeding initial data..."
    python scripts/development/seed_dev_data.py
fi

# Create RAG indexes if needed
if [ "$CREATE_RAG_INDEXES" = "true" ]; then
    echo "Creating RAG indexes..."
    python -c "
from src.rag.store.vector_store import VectorStore
store = VectorStore()
store.initialize_indexes()
"
fi

# Start the application
echo "Starting application..."
exec "$@"