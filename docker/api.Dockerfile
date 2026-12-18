FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-tur \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"

# INSTALL_ML=false gives a light image without torch (no local embeddings/reranker).
ARG INSTALL_ML=true
COPY pyproject.toml uv.lock README.md ./
RUN if [ "$INSTALL_ML" = "true" ]; then uv sync --frozen --no-dev --no-install-project --extra ml; \
    else uv sync --frozen --no-dev --no-install-project; fi
COPY src ./src
RUN if [ "$INSTALL_ML" = "true" ]; then uv sync --frozen --no-dev --extra ml; \
    else uv sync --frozen --no-dev; fi

EXPOSE 8000
CMD ["uvicorn", "mevzuatai.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
