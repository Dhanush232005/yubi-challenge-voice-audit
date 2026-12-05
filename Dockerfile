# syntax=docker/dockerfile:1.6
# -----------------------------------------------------------------------------
# STAGE 1: BUILDER
# -----------------------------------------------------------------------------
FROM python:3.11.9-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POETRY_VERSION=1.8.3 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/* \
    && pip install "poetry==${POETRY_VERSION}"

WORKDIR /app

# Copy ONLY dep files first for maximum layer caching
COPY pyproject.toml poetry.lock* ./

# Install deps - this is the expensive layer, cached if files don't change
RUN poetry install --no-root

# -----------------------------------------------------------------------------
# STAGE 2: MODEL PRE-FETCH (separate stage = cached independently)
# -----------------------------------------------------------------------------
FROM builder AS model-fetch

# Download sentence-transformer model to a known location
ENV HF_HOME=/opt/hf_cache \
    TRANSFORMERS_CACHE=/opt/hf_cache \
    SENTENCE_TRANSFORMERS_HOME=/opt/hf_cache

RUN python -c "from sentence_transformers import SentenceTransformer; \
    SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

# -----------------------------------------------------------------------------
# STAGE 3: RUNTIME
# -----------------------------------------------------------------------------
FROM python:3.11.9-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/local/bin:$PATH" \
    PYTHONPATH=/app \
    HF_HOME=/opt/hf_cache \
    TRANSFORMERS_CACHE=/opt/hf_cache \
    SENTENCE_TRANSFORMERS_HOME=/opt/hf_cache

WORKDIR /app

# Copy python packages from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy pre-downloaded model cache (separate layer = cached independently)
COPY --from=model-fetch /opt/hf_cache /opt/hf_cache

# Copy source LAST (changes most often, doesn't invalidate upper layers)
COPY src ./src
COPY tests ./tests
COPY data ./data
COPY benchmarks ./benchmarks
COPY pyproject.toml ./

CMD ["python", "-m", "src.api.cli", "run-demo"]