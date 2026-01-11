# docker/services/redis/Dockerfile
FROM redis:7-alpine

# Install additional tools
RUN apk add --no-cache \
    tzdata \
    && rm -rf /var/cache/apk/*

# Copy custom configuration
COPY docker/services/redis/redis.conf /usr/local/etc/redis/redis.conf

# Create data directory
RUN mkdir -p /data && chown redis:redis /data

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD redis-cli ping | grep -q PONG || exit 1

EXPOSE 6379

CMD ["redis-server", "/usr/local/etc/redis/redis.conf"]