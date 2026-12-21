FROM node:22-alpine AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
# alembic.ini and alembic/ must stay next to cla/ (run_migrations locates them relative to the package)
WORKDIR /app/backend
COPY backend/ ./
RUN uv sync --frozen --no-dev
COPY --from=frontend /build/frontend/dist /app/static
ENV STATIC_DIR=/app/static \
    DATABASE_PATH=/data/app.db
VOLUME ["/data"]
EXPOSE 8000
CMD ["uv","run","uvicorn","--factory","cla.api.app:create_default_app","--host","0.0.0.0","--port","8000"]
