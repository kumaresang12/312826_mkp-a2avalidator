# ---------- Stage 1: Build ----------
FROM python:3.12-slim AS builder

WORKDIR /build

# Copy source
COPY server.py .
COPY auth ./auth
COPY validator ./validator
COPY requirements.txt .

# Install deps for compilation
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

# Compile to optimized bytecode
RUN python -O -m compileall -b .

# Remove source .py files and caches
RUN find . -type f -name "*.py" -delete && \
    find . -type d -name "__pycache__" -exec rm -rf {} +

# ---------- Stage 2: Runtime ----------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# System deps required at runtime
RUN apt-get update -y \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends git curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY --from=builder /build/requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

# Runtime temp directory
RUN mkdir -p /tmp/repos

# Copy compiled bytecode only
COPY --from=builder /build/server.pyc ./server.pyc
COPY --from=builder /build/auth ./auth
COPY --from=builder /build/validator ./validator

EXPOSE 10000

# Run compiled entrypoint
CMD ["python", "server.pyc"]
