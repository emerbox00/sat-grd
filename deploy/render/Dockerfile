# Imagen única para Render (plan gratuito): el backend sirve la API y la aplicación web.
# Usa SQLite en disco efímero: al dormirse el servicio se pierden los datos y al despertar
# se recrea la demostración simulada. La clave de firma viene de SIGNING_KEY_B64 y no cambia.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV VITE_BASEMAP_TILES="https://tile.openstreetmap.org/{z}/{x}/{y}.png" \
    VITE_BASEMAP_ATTRIBUTION="© colaboradores de OpenStreetMap"
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATIC_DIR=/app/static PORT=10000 MALLOC_ARENA_MAX=2
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
COPY --from=web /web/dist /app/static
RUN useradd -m satgrd && chown -R satgrd /app
USER satgrd
EXPOSE 10000
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed --demo && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
