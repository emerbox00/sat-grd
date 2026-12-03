# Arquitectura técnica de TERRASCOPE (Fase 1)

## 1. Entorno examinado y decisiones

El desarrollo se hizo en un contenedor Linux con Python 3.13, Node 22, Chrome y acceso a los registros de paquetes (pip, npm, apt). Docker estaba instalado pero sin demonio, así que la base de datos se probó con un PostgreSQL 16 + PostGIS 3 instalado localmente. No existía un proyecto previo.

Se mantuvo la pila propuesta en el encargo, con estos ajustes:

| Decisión | Motivo |
|---|---|
| Geometrías guardadas como GeoJSON (columna JSON) y, en PostgreSQL, una columna PostGIS `geom` sincronizada por trigger con índice GIST | El mismo código y las mismas pruebas corren en SQLite (desarrollo rápido) y en PostGIS (producción). Las consultas espaciales usan `geom` cuando la base es PostgreSQL (ver filtro `bbox` en `GET /api/areas`). |
| Cálculo métrico con `pyproj.Geod` (elipsoidal) y CRS proyectado local (UTM o LAEA) | El encargo pide no medir en grados. Superficie, perímetro y longitud se calculan sobre el elipsoide WGS 84; las distancias entre geometrías (líneas de costa) se miden en UTM si el área cabe en un huso, o en una proyección azimutal de Lambert centrada en el área en caso contrario. |
| Autenticación con token HMAC-SHA256 y contraseñas PBKDF2 (biblioteca estándar) | Evita dependencias criptográficas adicionales en la Fase 1. Se puede sustituir por OIDC o JWT sin cambiar los routers, que solo dependen de `current_user` y `require_role`. |
| CesiumJS no incluido | No hay todavía datos 3D (LiDAR, DSM) que justifiquen su peso. MapLibre cubre la cartografía 2D. |
| Sin cola de tareas (Celery, RQ) | Los cálculos de Fase 1 son ligeros y se ejecutan en la petición. El motor ya registra cada ejecución (`analysis_runs`), lo que facilita moverlo a un trabajador asíncrono en la Fase 2. |

## 2. Diagrama de componentes

```mermaid
flowchart LR
  subgraph Navegador
    UI[React + TypeScript<br/>MapLibre · Recharts]
  end
  subgraph Backend[FastAPI]
    R[Routers /api<br/>auth · áreas · observaciones · análisis<br/>alertas · planes · exportación · fuentes]
    S[Seguridad<br/>token HMAC · roles · límite de intentos]
    IND[Motor de indicadores<br/>catálogo JSON → algoritmos]
    AL[Motor de alertas<br/>reglas · deduplicación · estados · prioridad]
    REP[Informes PDF/CSV/GeoJSON]
    GEO[geo.py<br/>Shapely · pyproj]
    AD[Adaptadores de fuentes<br/>manual · Copernicus STAC · Nominatim]
    ST[Almacenamiento de evidencias]
  end
  DB[(PostgreSQL + PostGIS<br/>o SQLite)]
  FS[(Disco / volumen)]
  EXT[(Servicios externos)]
  UI -- JSON/HTTPS --> R
  R --> S
  R --> IND --> GEO
  R --> AL
  R --> REP
  R --> AD --> EXT
  R --> ST --> FS
  IND --> DB
  AL --> DB
  R --> DB
```

Flujo principal: una observación nueva dispara una ejecución de análisis (`run_analysis`), que calcula los indicadores activos del área y guarda los resultados con sus observaciones de origen; a continuación `evaluate_rules` compara esos resultados con las reglas del área y crea o actualiza alertas.

## 3. Modelo de datos

| Tabla | Contenido | Notas de integridad |
|---|---|---|
| `organizations`, `users` | Organización y usuarios con rol `admin`, `analista` u `observador` | Toda consulta filtra por la organización del usuario |
| `areas` | Geometría (GeoJSON WGS 84), CRS métrico, bbox, metadatos, indicadores activos, línea base por variable, marca `is_simulated` | Código persistente `AR-…` además del UUID; se archivan, no se borran |
| `data_sources` | Registro de fuentes con cobertura, resolución, licencia, limitaciones y último estado verificado | El estado solo cambia tras una comprobación real |
| `observations` | Variable, valor, unidad, incertidumbre, geometría opcional, fecha de **adquisición** y de **procesamiento**, calidad, nubosidad, resolución, naturaleza (original, calculada, estimación, predicción, validado) | No se sobrescriben: una corrección crea la versión `n+1` con `supersedes_id` y marca la anterior como reemplazada |
| `evidence` | Archivos con SHA-256, tipo y tamaño | Validación de tipo por contenido (firma de archivo) |
| `analysis_runs`, `indicator_results` | Cada ejecución y cada valor, con estado, método versionado y observaciones de entrada | Histórico completo; nada se recalcula en silencio |
| `alert_rules`, `alerts`, `alert_events` | Reglas por área, alertas con clave de deduplicación y bitácora de eventos | Las reglas se desactivan en vez de borrarse |
| `action_plans`, `action_tasks` | Planes con origen del coste, aprobación y alternativas | Editar un plan aprobado revoca la aprobación |
| `audit_log` | Registro de operaciones (quién, qué, cuándo, antes/después) | Fuente del historial del área |

En PostgreSQL la migración `0002_postgis` añade `geom geometry(Geometry,4326)` a `areas` y `observations`, los triggers de sincronización y los índices GIST. Hay índices compuestos por área, variable y fecha de adquisición.

## 4. Motor de indicadores

El catálogo (`backend/app/catalog/indicators.json`) describe 22 indicadores con todos los campos pedidos (fórmula, unidad, método, fuente, resolución, frecuencia, sentido de interpretación, incertidumbre, estado de validación, limitaciones, visualización, requisitos y regla sugerida). 17 están implementados mediante 13 algoritmos reutilizables (`last_value`, `delta_baseline`, `linear_rate`, `quadratic_accel`, `line_displacement`, `polygon_area_delta`, etc.). Añadir un indicador que use un algoritmo existente solo requiere editar el JSON.

Reglas del motor:

- Una observación se excluye si está reemplazada, si su calidad es `no_valida` o si su nubosidad supera `MAX_CLOUD_COVER_PCT`. El motivo queda registrado.
- Cada resultado tiene estado `ok`, `datos_insuficientes` o `requiere_validacion`. No se interpolan fechas ni se rellenan huecos.
- La incertidumbre se propaga en cuadratura en las diferencias y se reporta como error estándar en las regresiones.
- El cambio de NDVI pasa a «requiere validación» si las dos fechas no caen en la misma época del año (±45 días). El desplazamiento de línea de costa siempre requiere validación porque no corrige marea ni distingue erosión de acreción.
- No se construyen índices compuestos por promedio. La escala de condición por inspección es ordinal y no se mezcla con otros indicadores.

## 5. Alertas y prioridad

Las alertas solo nacen de reglas explícitas (indicador, operador, umbral, nivel, tipo). Una regla mantiene como máximo una alerta abierta: si vuelve a cumplirse con las mismas observaciones no pasa nada; con observaciones nuevas se registra una repetición y se actualiza el valor. Estados: nueva, en revisión, confirmada, descartada, asignada, en intervención y resuelta, con transiciones controladas; confirmar o descartar exige comentario.

La prioridad es una puntuación de ordenación con componentes visibles (nivel, confirmación, persistencia, confianza). Una alerta crítica confirmada prevalece sobre cualquier otra puntuación. La interfaz y la API advierten que la puntuación no es una probabilidad de falla.

## 6. Seguridad

Autenticación obligatoria en todos los endpoints salvo `/api/health` y el inicio de sesión; escritura restringida a `admin` y `analista`; archivado de áreas solo para `admin`; aislamiento por organización (verificado por prueba); límite de intentos de inicio de sesión; validación de archivos por contenido; descargas de evidencias autenticadas; secretos solo por variables de entorno; `SECRET_KEY` obligatoria en producción.

## 7. Riesgos técnicos principales

1. **Datos satelitales reales.** La Fase 1 consulta el catálogo STAC de Copernicus (verificado: devuelve escenas Sentinel-2 L2A reales con su nubosidad), pero no descarga ni procesa imágenes; los índices como el NDVI se introducen o importan. La descarga exige credenciales CDSE y la gestión de cuotas.
2. **Interpretación indebida.** Mitigado con estados explícitos, advertencias, naturaleza de cada dato y la distinción entre recomendación automática y decisión aprobada. Sigue siendo necesario un protocolo de validación profesional en cada organización.
3. **Escala.** Los cálculos son síncronos. Para muchas áreas o rásteres grandes habrá que mover el motor a trabajadores asíncronos y almacenamiento de objetos (S3/MinIO).
4. **Servicios públicos con límites de uso** (teselas OSM, Nominatim). En producción conviene usar proveedores o instancias propias; ambos son configurables.
5. **Autenticación propia.** Adecuada para un prototipo; para infraestructura crítica se recomienda OIDC con doble factor.
