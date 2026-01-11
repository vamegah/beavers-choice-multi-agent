# docker/services/postgres/Dockerfile
FROM postgres:15-alpine

# Install additional tools
RUN apk add --no-cache \
    postgresql-contrib \
    postgresql-plpython3 \
    && rm -rf /var/cache/apk/*

# Copy initialization scripts
COPY docker/services/postgres/init.sql /docker-entrypoint-initdb.d/

# Copy custom configuration
COPY docker/services/postgres/postgresql.conf /etc/postgresql/postgresql.conf

# Set permissions
RUN chown -R postgres:postgres /etc/postgresql/postgresql.conf

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD pg_isready -U $POSTGRES_USER -d $POSTGRES_DB || exit 1

EXPOSE 5432
