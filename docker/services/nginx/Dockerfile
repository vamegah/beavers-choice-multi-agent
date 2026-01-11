# docker/services/nginx/Dockerfile
FROM nginx:1.25-alpine

# Install additional modules
RUN apk add --no-cache \
    openssl \
    certbot \
    certbot-nginx \
    && rm -rf /var/cache/apk/*

# Remove default configuration
RUN rm /etc/nginx/conf.d/default.conf

# Copy custom configuration
COPY docker/services/nginx/nginx.conf /etc/nginx/nginx.conf
COPY docker/services/nginx/conf.d/ /etc/nginx/conf.d/

# Copy SSL certificates (if available)
COPY docker/services/nginx/ssl/ /etc/nginx/ssl/

# Create directories
RUN mkdir -p /var/log/nginx /var/cache/nginx \
    && chown -R nginx:nginx /var/log/nginx /var/cache/nginx

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD nginx -t || exit 1

EXPOSE 80 443

CMD ["nginx", "-g", "daemon off;"]
