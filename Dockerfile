# syntax=docker/dockerfile:1.6

# -----------------------------------------------------------------------------
# Single-stage, optimized for fast builds
# -----------------------------------------------------------------------------
FROM python:3.11.9-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf_cache \
    TRANSFORMERS_CACHE=/opt/hf_cache \
    SENTENCE_TRANSFORMERS_HOME=/opt/hf_cache \
    PYTHONPATH=/app

WORKDIR /app

# Install only what we absolutely need - no build-essential (we use only wheels)
# pip wheels for torch-cpu, sentence-transformers, numpy, blake3 all exist pre-built
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download model (critical for offline reproducibility)
RUN python -c "from sentence_transformers import SentenceTransformer; \
    SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

# Copy source last (changes most often, doesn't invalidate deps layer)
COPY src ./src
COPY tests ./tests
COPY data ./data
COPY benchmarks ./benchmarks

CMD ["python", "-m", "src.api.cli", "run-demo"]