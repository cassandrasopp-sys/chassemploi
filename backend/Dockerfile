# Image unique pour l'API et le worker (même code, commande différente).
# Étape 1 : compilation du frontend ; étape 2 : image Python minimale, utilisateur non root.
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production \
    STORAGE_DIR=/data/storage
WORKDIR /app/backend
COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-cache-dir .
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
# L'API sert l'interface compilée : un seul service à exposer.
COPY --from=frontend /build/dist /app/frontend/dist
RUN useradd --system --uid 10001 chassemploi && mkdir -p /data/storage && chown -R chassemploi /data
USER chassemploi
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
# Les migrations sont appliquées au démarrage, puis l'API est lancée.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
