FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY apps/api ./apps/api
COPY packages/rule_engine ./packages/rule_engine

ENV PYTHONPATH="/app/apps/api:/app/packages/rule_engine"
ENV SHIELD_ARTIFACT_DIR="/data/artifacts"
ENV SHIELD_SIGNING_KEY_PATH="/data/keys/shield-ed25519.pem"

EXPOSE 8080
CMD ["uv", "run", "--no-sync", "uvicorn", "shield_api.main:app", "--host", "0.0.0.0", "--port", "8080"]
