# API de TERRASCOPE

La especificación OpenAPI completa está en `docs/openapi.json` y, con el backend en marcha, en `http://localhost:8000/docs` (Swagger) y `/redoc`.

Todas las rutas, salvo `POST /api/auth/login` y `GET /api/health`, requieren la cabecera `Authorization: Bearer <token>`. Las rutas de escritura requieren rol `admin` o `analista`.

## Convenciones

- Coordenadas en GeoJSON, WGS 84, orden `[longitud, latitud]`.
- Fechas en ISO 8601. Se almacenan en UTC; si llegan con zona horaria se convierten.
- `acquisition_date` es la fecha de la toma; `processing_date` la asigna el servidor.
- Errores: `{"detail": "...", "errores": [{"campo": "...", "mensaje": "..."}]}` con 401, 403, 404, 409 (transición no permitida o conflicto de versión), 422 (validación), 429 (límite de intentos), 502/503 (servicio externo no disponible).

## Ejemplo mínimo

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"analista@terrascope.local","password":"..."}' | python -c "import sys,json;print(json.load(sys.stdin)['token'])")
H="Authorization: Bearer $TOKEN"

# Crear un área
curl -s -X POST localhost:8000/api/areas -H "$H" -H 'Content-Type: application/json' -d '{
  "name":"Talud km 4","domain":"geodinamica",
  "geometry":{"type":"Polygon","coordinates":[[[-74.80,10.90],[-74.79,10.90],[-74.79,10.91],[-74.80,10.91],[-74.80,10.90]]]}}'

# Regla y observación (devuelve las alertas generadas)
curl -s -X POST localhost:8000/api/areas/$AREA/rules -H "$H" -H 'Content-Type: application/json' \
  -d '{"name":"Desplazamiento > 10 mm","indicator_code":"INF-DESPL-VERTICAL","operator":"abs_gt","threshold":10,"level":"alta"}'
curl -s -X POST localhost:8000/api/areas/$AREA/observations -H "$H" -H 'Content-Type: application/json' \
  -d '{"kind":"medicion","variable":"desplazamiento_vertical_mm","value":-14.5,"unit":"mm","uncertainty":1.5,"acquisition_date":"2026-11-08T10:00:00Z"}'
```

## Rutas

| Método | Ruta | Operación | Grupo |
|---|---|---|---|
| POST | `/api/auth/login` | Login | autenticación |
| GET | `/api/auth/me` | Me | autenticación |
| GET | `/api/areas` | List Areas | áreas |
| POST | `/api/areas` | Post Area | áreas |
| POST | `/api/areas/import` | Import Geojson | áreas |
| GET | `/api/areas/{area_id}` | Get One | áreas |
| PATCH | `/api/areas/{area_id}` | Patch Area | áreas |
| DELETE | `/api/areas/{area_id}` | Archive Area | áreas |
| PUT | `/api/areas/{area_id}/baseline` | Set Baseline | áreas |
| GET | `/api/areas/{area_id}/history` | History | áreas |
| GET | `/api/areas/{area_id}/observations` | List Obs | observaciones |
| POST | `/api/areas/{area_id}/observations` | Create Obs | observaciones |
| POST | `/api/observations/{obs_id}/correct` | Correct Obs | observaciones |
| POST | `/api/observations/{obs_id}/evidence` | Upload Evidence | observaciones |
| GET | `/api/evidence/{ev_id}/file` | Download Evidence | observaciones |
| POST | `/api/areas/{area_id}/observations/import-csv` | Import Csv | observaciones |
| POST | `/api/areas/{area_id}/field-captures` | Receive Capture | captura en campo |
| GET | `/api/catalog/indicators` | Catalog | análisis |
| POST | `/api/areas/{area_id}/analysis` | Run | análisis |
| GET | `/api/areas/{area_id}/indicators` | Latest | análisis |
| GET | `/api/areas/{area_id}/indicators/{code}/history` | Ind History | análisis |
| GET | `/api/areas/{area_id}/variables` | Variables | análisis |
| GET | `/api/areas/{area_id}/compare` | Compare | análisis |
| GET | `/api/areas/{area_id}/rules` | Rules | análisis |
| POST | `/api/areas/{area_id}/rules` | Add Rule | análisis |
| GET | `/api/areas/{area_id}/rules/suggested` | Suggested | análisis |
| PATCH | `/api/rules/{rule_id}` | Edit Rule | análisis |
| DELETE | `/api/rules/{rule_id}` | Delete Rule | análisis |
| GET | `/api/alerts` | List Alerts | alertas |
| GET | `/api/alerts/{alert_id}` | Get One | alertas |
| POST | `/api/alerts/{alert_id}/status` | Set Status | alertas |
| POST | `/api/alerts/{alert_id}/assign` | Assign | alertas |
| POST | `/api/alerts/{alert_id}/comments` | Comment | alertas |
| POST | `/api/plans` | Create Plan | planes de acción |
| GET | `/api/plans` | List Plans | planes de acción |
| GET | `/api/plans/{plan_id}` | Get One | planes de acción |
| PATCH | `/api/plans/{plan_id}` | Edit | planes de acción |
| POST | `/api/plans/{plan_id}/status` | Set Status | planes de acción |
| POST | `/api/plans/{plan_id}/tasks` | Add Task | planes de acción |
| POST | `/api/plans/{plan_id}/tasks/{task_id}/toggle` | Toggle Task | planes de acción |
| GET | `/api/plans/{plan_id}/alternatives` | Alternatives | planes de acción |
| GET | `/api/areas/{area_id}/export/observations.csv` | Obs Csv | informes y exportación |
| GET | `/api/areas/{area_id}/export/indicators.csv` | Ind Csv | informes y exportación |
| GET | `/api/areas/{area_id}/export/alerts.csv` | Alerts Csv | informes y exportación |
| GET | `/api/areas/{area_id}/export/geojson` | Area Geojson | informes y exportación |
| GET | `/api/areas/{area_id}/report.pdf` | Report | informes y exportación |
| GET | `/api/export/areas.geojson` | All Areas | informes y exportación |
| GET | `/api/areas/{area_id}/expediente.json` | Expediente Json | informes y exportación |
| GET | `/api/areas/{area_id}/expediente.pdf` | Expediente Pdf | informes y exportación |
| GET | `/api/areas/{area_id}/expediente.zip` | Expediente Zip | informes y exportación |
| GET | `/api/health` | Health | general |
| GET | `/api/public/signing-key` | Signing Key | general |
| GET | `/api/sources` | Sources | general |
| POST | `/api/sources/{code}/check` | Check Source | general |
| GET | `/api/sources/copernicus/search` | Copernicus Search | general |
| GET | `/api/geocode` | Geocode | general |
| GET | `/api/dashboard/summary` | Summary | general |

Sin autenticación: `POST /api/auth/login`, `GET /api/health` y `GET /api/public/signing-key`.
