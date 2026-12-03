# TERRASCOPE

Plataforma web para monitorear cambios físicos en infraestructuras, laderas, costas, parcelas agrícolas y zonas urbanas. Esta entrega corresponde a la **Fase 1 (prototipo funcional)**: permite delimitar un área en cualquier parte del planeta, registrar observaciones fechadas, calcular indicadores con su método e incertidumbre, generar alertas por reglas, convertirlas en planes de acción y exportar informes.

El sistema separa cuatro niveles: observación (lo que se registró), medición (lo que se calculó y cómo), interpretación (comparación con línea base y umbrales) y acción (planes, con distinción entre recomendación automática y decisión aprobada por un profesional).

## Puesta en marcha con Docker

```bash
cp .env.example .env          # complete SECRET_KEY, POSTGRES_PASSWORD y DEMO_PASSWORD
docker compose up --build
```

- Aplicación: http://localhost:8080
- API y documentación interactiva (Swagger): http://localhost:8000/docs

Con `DEMO_SEED=true` se crean tres usuarios (`admin@`, `analista@` y `observador@terrascope.local`, con la contraseña de `DEMO_PASSWORD`) y cuatro áreas **simuladas**, marcadas como tales en toda la interfaz y en los informes.

> La configuración de Docker no se pudo ejecutar en el entorno donde se desarrolló (no había demonio Docker). Los mismos pasos sí se ejecutaron fuera de contenedores, con PostgreSQL 16 + PostGIS 3. Ver `docs/ESTADO_FASE1.md`.

## Puesta en marcha sin Docker

Requisitos: Python 3.12 o superior, Node 20 o superior y, opcionalmente, PostgreSQL con PostGIS (sin él se usa SQLite).

```bash
# Backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=sqlite:///./terrascope.db      # o postgresql+psycopg://usuario:clave@localhost/terrascope
export SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))")
alembic upgrade head
python -m app.seed --demo                          # sin --demo: solo fuentes y usuarios
uvicorn app.main:app --reload --port 8000

# Frontend (otra terminal)
cd frontend
npm ci
npm run dev                                        # http://localhost:5173 (proxy /api → :8000)
```

## Pruebas

```bash
cd backend && pytest -q                                           # 28 pruebas, SQLite
TEST_DATABASE_URL=postgresql+psycopg://...  pytest -q             # las mismas 28 contra PostGIS
cd frontend && npm test && npm run build                          # unitarias + verificación de tipos
python e2e/flujo_completo.py --url http://localhost:4173          # navegador real (Playwright + Chrome)
```

La prueba E2E recorre los 16 criterios de aceptación en un navegador: inicia sesión, dibuja un polígono con el ratón, crea el área, configura un umbral, registra dos observaciones, verifica la alerta, la confirma, crea y cambia de estado un plan, consulta el historial, descarga PDF y CSV y recarga la página.

## Estructura

```
backend/   FastAPI, SQLAlchemy, Alembic, motor de indicadores y alertas, informes PDF
frontend/  React + TypeScript + MapLibre GL + Recharts
e2e/       prueba de extremo a extremo en navegador
docs/      arquitectura, API, estado de la fase y OpenAPI
```

Documentación detallada: `docs/ARQUITECTURA.md`, `docs/API.md` y `docs/ESTADO_FASE1.md`.
