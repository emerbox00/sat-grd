# API de SAT-GRD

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
  -d '{"email":"analista@satgrd.local","password":"..."}' | python -c "import sys,json;print(json.load(sys.stdin)['token'])")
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
| GET | `/api/auth/registro-opciones` | Register Options | autenticación |
| POST | `/api/auth/login` | Login | autenticación |
| GET | `/api/auth/me` | Me | autenticación |
| PATCH | `/api/auth/me` | Update Me | autenticación |
| POST | `/api/auth/register` | Register | autenticación |
| GET | `/api/areas` | List Areas | áreas |
| POST | `/api/areas` | Post Area | áreas |
| POST | `/api/areas/superpuestas` | Overlapping Areas | áreas |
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
| POST | `/api/field-captures` | Receive Loose Capture | captura en campo |
| GET | `/api/field-captures/loose` | List Loose | captura en campo |
| GET | `/api/field-captures/loose/{cap_id}/file` | Loose File | captura en campo |
| POST | `/api/field-captures/loose/assign` | Assign Loose | captura en campo |
| GET | `/api/areas/{area_id}/clima` | Area Climate | contexto ambiental |
| GET | `/api/areas/{area_id}/relieve` | Area Relief | contexto ambiental |
| GET | `/api/areas/{area_id}/linea-costa` | Area Shoreline | contexto ambiental |
| POST | `/api/areas/{area_id}/historico` | Start History | contexto ambiental |
| GET | `/api/areas/{area_id}/historico` | List History | contexto ambiental |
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
| POST | `/api/alerts/{alert_id}/inspections` | Request Inspection | inspecciones |
| GET | `/api/inspections` | List Inspections | inspecciones |
| GET | `/api/inspections/{iid}` | Get One | inspecciones |
| POST | `/api/inspections/{iid}/resolve` | Resolve | inspecciones |
| POST | `/api/inspections/{iid}/cancel` | Cancel | inspecciones |
| GET | `/api/inspectors` | Inspectors | inspecciones |
| GET | `/api/areas/{area_id}/anomalias` | Anomalies | monitoreo |
| GET | `/api/areas/{area_id}/sellos` | Seals | monitoreo |
| POST | `/api/areas/{area_id}/sellos` | Seal Now | monitoreo |
| GET | `/api/areas/{area_id}/timelapse/info` | Timelapse Info | monitoreo |
| GET | `/api/areas/{area_id}/timelapse` | Timelapse File | monitoreo |
| GET | `/api/areas/{area_id}/mensual` | Monthly Status | monitoreo |
| PUT | `/api/areas/{area_id}/mensual` | Monthly Toggle | monitoreo |
| POST | `/api/areas/{area_id}/mensual/ejecutar` | Monthly Run Now | monitoreo |
| GET | `/api/notificaciones` | Notifications | monitoreo |
| POST | `/api/notificaciones/prueba` | Test Mail | monitoreo |
| POST | `/api/tareas/ejecutar` | Run Tasks | monitoreo |
| GET | `/api/tareas/estado` | Tasks State | monitoreo |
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
| GET | `/api/areas/{area_id}/lugar` | Area Place | general |
| POST | `/api/areas/{area_id}/publicaciones` | Publish | expedientes publicados |
| GET | `/api/areas/{area_id}/publicaciones` | Area Publications | expedientes publicados |
| POST | `/api/publicaciones/{slug}/retirar` | Withdraw | expedientes publicados |
| GET | `/api/public/expedientes` | Public List | expedientes publicados |
| GET | `/api/public/expedientes/{slug}` | Public Meta | expedientes publicados |
| GET | `/api/public/expedientes/{slug}/expediente.zip` | Public Zip | expedientes publicados |
| GET | `/api/public/expedientes/{slug}/expediente.json.ots` | Public Ots | expedientes publicados |
| GET | `/api/users` | List Users | personas |
| POST | `/api/users` | Create User | personas |
| PATCH | `/api/users/{uid}` | Update User | personas |
| DELETE | `/api/users/{uid}` | Erase User | personas |
| POST | `/api/users/{uid}/password` | Reset Password | personas |
| GET | `/api/areas/{area_id}/participantes` | Participants | personas |

Sin autenticación: `POST /api/auth/login`, `GET /api/health`, `GET /api/public/signing-key`, las rutas `/api/public/...` de expedientes publicados y `POST /api/tareas/ejecutar` (esta última pide la cabecera `X-Cron-Token` con el valor de `CRON_TOKEN`).
