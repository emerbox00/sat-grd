# Estado de la Fase 1: implementado, verificado y pendiente

Fecha: 23 de noviembre de 2026 · versión 0.1.0

## Verificación realizada

| Prueba | Resultado |
|---|---|
| Backend, `pytest` sobre SQLite | 28/28 superadas |
| Backend, las mismas 28 sobre PostgreSQL 16 + PostGIS 3 (migraciones Alembic incluidas) | 28/28 superadas; triggers `geom` e índices GIST comprobados |
| Frontend, `tsc` en modo estricto + `vite build` | sin errores |
| Frontend, `vitest` | 4/4 superadas |
| E2E en Chrome real (Playwright), base de datos nueva | 19 pasos superados, sin errores de consola ni respuestas 500 |
| Conexión real a Copernicus STAC | HTTP 200; la búsqueda devolvió escenas Sentinel-2 L2A reales sobre un área de prueba |
| Búsqueda geográfica real (Nominatim) | resultados correctos para «Barranquilla» |
| Informe PDF | generado y revisado visualmente (tablas, gráfico, alertas, limitaciones) |

Durante la prueba E2E apareció un fallo real: las observaciones con archivo adjunto devolvían error 500 al listarse. Se corrigió y se añadió una prueba de regresión.

## Criterios de aceptación

Los 16 criterios se recorren en `e2e/flujo_completo.py`: abrir la aplicación, consultar el mapa, crear un área dibujándola con el ratón, guardar coordenadas y metadatos, asociar dos observaciones con fechas distintas, compararlas, ver la línea de tiempo y los indicadores, configurar un umbral y generar una alerta reproducible, abrir su evidencia, crear un plan, cambiar su estado, consultar el historial, exportar PDF y CSV y recargar sin perder datos.

## Funcionalidades implementadas

- Explorador cartográfico (MapLibre): búsqueda por topónimo o «lat, lon», dibujo de punto, corredor, polígono y rectángulo, coordenadas por texto, importación GeoJSON (una o varias entidades), escala, coordenadas del cursor, leyenda y capa base desactivable.
- Áreas con identificador persistente, CRS métrico automático, medidas geodésicas, metadatos editables, línea base por variable y archivado.
- Observaciones con fecha de adquisición y de procesamiento, calidad, nubosidad, resolución, naturaleza del dato, incertidumbre, geometría opcional, evidencias con SHA-256, importación CSV atómica y corrección por versiones.
- Catálogo de 22 indicadores (17 calculables) y motor con estados explícitos y propagación de incertidumbre.
- Comparación de dos fechas: diferencia numérica, superficie ganada y perdida, desplazamiento de líneas, advertencias (estacionalidad, resolución, validez), cortina deslizante, transparencia y superposición en el mapa.
- Reglas de alerta configurables y sugeridas, deduplicación, siete estados con transiciones controladas, asignación, comentarios y prioridad explicada.
- Planes de acción desde alertas confirmadas o desde el área, tareas, aprobación profesional, alternativas comparables y coste con origen declarado.
- Dashboard con cifras calculadas desde la base de datos, tarjetas que abren su origen, mapa, situaciones prioritarias, gráficos y filtro temporal global.
- Historial por área, informe PDF, exportaciones CSV y GeoJSON.
- Fuentes de datos con verificación real de conexión y consulta en vivo de escenas Sentinel-2 por área.
- Roles, aislamiento por organización, límite de intentos y validación de archivos.
- Datos de demostración simulados, marcados en interfaz, API, CSV e informes.

## Limitaciones conocidas

- `docker compose` no se ejecutó: el entorno no tenía demonio Docker. Los Dockerfile y el compose siguen los pasos que sí se probaron fuera de contenedores.
- No se descargan ni procesan imágenes satelitales; el NDVI y otras variables se introducen o importan.
- Las imágenes de evidencia se georreferencian con la extensión del área, sin ajuste de puntos de control.
- Notificaciones solo dentro de la aplicación; no hay correo ni SMS.
- Cálculos síncronos; sin tareas programadas.
- La interfaz no se probó en tabletas ni móviles reales, aunque tiene diseño adaptable.
- Gestión de usuarios por semilla o base de datos; no hay pantalla de administración.

## Dependencias pendientes

- Credenciales CDSE (`CDSE_CLIENT_ID`, `CDSE_CLIENT_SECRET`) para descargar productos Copernicus.
- Proveedor de teselas y de geocodificación para producción.
- Protocolo de inspección y escalas de condición de cada organización.
- Umbrales normativos por tipo de activo, que deben definir especialistas.

## Próximos pasos (Fase 2)

1. Descarga de escenas Sentinel-2 L2A con OAuth CDSE, recorte al área y máscara de nubes con la banda SCL.
2. Cálculo automático de NDVI medio por área con Rasterio y registro como `medicion_calculada` con su versión.
3. Trabajador asíncrono y tareas programadas según la periodicidad del área, con alertas por falta de datos.
4. Almacenamiento de objetos (MinIO/S3) para rásteres y evidencias.
5. Pantalla de usuarios y roles, y notificaciones por correo con credenciales configuradas.
6. Ejecutar y validar `docker compose` en una máquina con Docker.
