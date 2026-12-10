# syntax=docker/dockerfile:1
FROM python:3.15-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_HTTP_TIMEOUT=120
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
# torch from the CPU-only index: the default Linux wheels pull ~3 GB of CUDA libraries.
RUN uv venv /app/.venv \
    && uv pip install --python /app/.venv/bin/python torch \
       --index-url https://download.pytorch.org/whl/cpu \
       --extra-index-url https://pypi.org/simple --index-strategy unsafe-best-match \
    && uv export --frozen --no-dev --no-emit-project --no-hashes \
       | grep -vE '^(nvidia-|cuda-|triton|torch==)' > /tmp/req.txt \
    && uv pip install --python /app/.venv/bin/python -r /tmp/req.txt \
    && uv pip install --python /app/.venv/bin/python --no-deps .

FROM python:3.15-slim
RUN useradd --create-home --uid 1000 ska
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" \
    HF_HOME=/app/.cache/hf \
    PYTHONUNBUFFERED=1
COPY --from=builder /app/.venv /app/.venv
COPY data/corpus /app/data/corpus
# Prefetch the reranker so the container needs no network for it at runtime.
RUN python -c "from sentence_transformers import CrossEncoder; CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')" \
    && mkdir -p /app/var && chown -R ska:ska /app
USER ska
ENV HF_HUB_OFFLINE=1
EXPOSE 8000
CMD ["uvicorn", "ska.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
