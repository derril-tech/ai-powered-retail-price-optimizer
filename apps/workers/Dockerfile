FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY apps/workers/requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy worker code
COPY apps/workers/ .

# Copy shared packages
COPY packages/ ./packages/

# Set environment variables
ENV PYTHONPATH=/app:/app/packages
ENV PYTHONUNBUFFERED=1

# Create entrypoint script
RUN echo '#!/bin/bash\n\
case "$WORKER_TYPE" in\n\
    "ingest")\n\
        exec python ingest_worker.py\n\
        ;;\n\
    "feature")\n\
        exec python feature_worker.py\n\
        ;;\n\
    "elasticity")\n\
        exec python elasticity_worker.py\n\
        ;;\n\
    "demand")\n\
        exec python demand_worker.py\n\
        ;;\n\
    "optimizer")\n\
        exec python optimizer_worker.py\n\
        ;;\n\
    "publish")\n\
        exec python publish_worker.py\n\
        ;;\n\
    "sim")\n\
        exec python sim_worker.py\n\
        ;;\n\
    "report")\n\
        exec python report_worker.py\n\
        ;;\n\
    "analytics")\n\
        exec python analytics_worker.py\n\
        ;;\n\
    *)\n\
        echo "Unknown worker type: $WORKER_TYPE"\n\
        exit 1\n\
        ;;\n\
esac' > /app/entrypoint.sh && chmod +x /app/entrypoint.sh

# Set entrypoint
ENTRYPOINT ["/app/entrypoint.sh"]
