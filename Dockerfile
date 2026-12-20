# syntax=docker/dockerfile:1
# Contexto de construcción: la raíz del repositorio (el back y el front leen shared/).
# Destinos: api (FastAPI) y web (nginx con el front y proxy /api).

FROM node:24-alpine AS frontend
WORKDIR /srv/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY shared/ /srv/shared/
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS api
# FG_ENV=prod: sin secretos el contenedor falla al arrancar en vez de usar los de desarrollo.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    FG_ENV=prod FG_SHARED_DIR=/srv/shared FG_STORAGE_DIR=/data/uploads
WORKDIR /srv/backend
COPY backend/pyproject.toml ./
COPY backend/app/ ./app/
RUN pip install --no-cache-dir --disable-pip-version-check . \
    && rm -rf build *.egg-info \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /data/uploads && chown -R appuser:appuser /data
COPY shared/ /srv/shared/
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=6 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
# Un solo proceso: la creación de tablas y triggers al arrancar no está pensada para varios a la vez.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

FROM nginx:1.30.7-alpine AS web
COPY <<'NGINX' /etc/nginx/conf.d/default.conf
server {
    listen 80;
    server_tokens off;
    root /usr/share/nginx/html;
    client_max_body_size 11m;

    # DNS interno de Docker: se vuelve a resolver api si el contenedor se recrea.
    resolver 127.0.0.11 valid=10s;

    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy no-referrer always;
    add_header X-Frame-Options DENY always;
    add_header Content-Security-Policy "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'" always;

    location /api/ {
        set $api http://api:8000;
        proxy_pass $api;
        # La API ya las envía y nginx las añade para todo: así no salen repetidas.
        proxy_hide_header X-Content-Type-Options;
        proxy_hide_header Referrer-Policy;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
NGINX
COPY --from=frontend /srv/frontend/dist/ /usr/share/nginx/html/
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=5s --retries=6 CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1/api/health"]
