FROM node:22-slim AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci --no-audit --legacy-peer-deps
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS runtime

WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.13.3 /uv /usr/local/bin/uv

COPY backend/ ./backend/
RUN uv --directory backend sync --frozen --no-dev

COPY --from=frontend-builder /app/frontend/dist ./frontend/dist
COPY data/uruguay_claro.db ./data/uruguay_claro.db

ENV READONLY_DB=1 PYTHONUNBUFFERED=1 PORT=8080
EXPOSE 8080

CMD ["sh", "-c", "uv --directory backend run --no-sync uvicorn uruguay_claro_backend.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
