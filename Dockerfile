FROM python:3.12-alpine

# Create a non-root user
RUN addgroup -S appgroup && adduser -S appuser -G appgroup

WORKDIR /app

# Copy only the application source
COPY app/main.py .

# Switch to non-root user
USER appuser

# Environment defaults (overridden by docker-compose)
ENV MODE=stable \
    APP_VERSION=1.0.0 \
    APP_PORT=3000 \
    PYTHONUNBUFFERED=1

EXPOSE 3000

# Docker-level health check
HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -qO- http://localhost:3000/healthz || exit 1

CMD ["python", "main.py"]