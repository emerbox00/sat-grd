# Estado de la Fase 1b: evidencia verificable para la convocatoria Mozilla 2027

Fecha: 3 de diciembre de 2026 · versión 0.2.0 · parte de la Fase 1 (ver `ESTADO_FASE1.md`), cuyas funciones siguen igual.

El proyecto se llamaba TERRASCOPE y desde el 3 de diciembre se llama SAT-GRD. Los identificadores de formato pasaron a `satgrd-expediente/1.0`, `satgrd-captura/1` y `satgrd-registro/1`. Después del cambio se repitieron todas las pruebas de esta tabla con el mismo resultado.

## Verificación realizada

| Prueba | Resultado |
|---|---|
| Backend con `pytest` sobre SQLite | 35 superadas y 1 omitida (la del trigger, que solo existe en PostgreSQL) |
| Backend con `pytest` sobre PostgreSQL 16 + PostGIS 3 | 36 de 36 superadas |
| Migración 0003 en SQLite y PostgreSQL | subida, bajada y nueva subida sin errores |
| Frontend: tipos estrictos y `vite build` (aplicación, verificador y service worker) | sin errores |
| Frontend: `vitest` | 10 de 10 superadas, 6 de ellas comprueban en JavaScript un expediente generado por el backend en Python |
| E2E de la Fase 1 (`e2e/flujo_completo.py`) en Chrome | 19 pasos superados después de los cambios |
| E2E de la Fase 1b (`e2e/captura_y_verificador.py`) en Chrome con emulación de Pixel 7 | 11 pasos superados, incluido el expediente de ejemplo |
| Búsqueda de secretos en todo el historial de git con detect-secrets, más patrones manuales | sin secretos reales; 27 falsos positivos revisados y aceptados en `.secrets.baseline` |

Las 28 pruebas originales del backend siguen pasando sin cambios.

### Qué cubre el E2E de captura

Prueba con emulación de un Pixel 7, GPS simulado y modo sin conexión de Playwright:

1. Se inicia sesión con conexión y el service worker toma control de la página.
2. Se corta la red y se recarga: la aplicación abre desde el teléfono y conserva la sesión y el área elegida.
3. Se capturan dos fotos sin señal. Se comprueba que el hash mostrado es exactamente el SHA-256 del archivo y que las capturas quedan en IndexedDB.
4. Se recarga otra vez sin red: las capturas siguen ahí.
5. Vuelve la red: se sincronizan solas.
6. El servidor tiene hora de captura y de recepción distintas, y el hash coincide.
7. En el escritorio se descargan el expediente ZIP y el PDF.
8. En una sesión sin login, el verificador da por bueno el expediente íntegro.
9. El verificador rechaza una foto con un solo bit cambiado.
10. El verificador detecta un registro editado dentro del JSON.
11. El expediente de ejemplo, con datos simulados, carga y pasa.

### Qué no se probó

- Un celular real con cámara y GPS reales. La prueba en emulación usa archivos y coordenadas inyectados. Falta probar en Android con Chrome y en iPhone con Safari, incluida la instalación como aplicación.
- iOS: Safari borra los datos guardados de un sitio que no se abre en 7 días si no está instalado en la pantalla de inicio. Si se cumple, las capturas pendientes se perderían. Hay que recomendar instalarla y medirlo en un iPhone.
- Fotos HEIC de iPhone: el servidor las acepta, pero la vista previa en navegadores que no leen HEIC no se probó.
- El despliegue en un servidor real con HTTPS, la publicación en GitHub Pages y la ejecución de los flujos de GitHub Actions. Los archivos existen; no se pudieron ejecutar desde el entorno de desarrollo.

## Implementado

1. **Registro encadenado por área** (`ledger_entries`). Cada creación o edición de área, observación o evidencia añade una entrada con `SHA-256(hash_anterior + "\n" + contenido)`. En PostgreSQL un trigger impide modificar o borrar entradas. Los datos anteriores a la cadena se incorporan marcados como retroactivos.
2. **Firma Ed25519** de cada expediente, con clave tomada de `SIGNING_KEY_B64` y huella publicada en `/api/public/signing-key` sin autenticación.
3. **Expediente por área** en JSON, PDF y ZIP con las evidencias. Contiene cada observación con hash, origen, fecha de captura, fecha de recepción, versiones, marcas de integridad y una sección de límites. El formato está documentado en `docs/FORMATO_EXPEDIENTE.md`.
4. **Verificador público estático** (`/verificador.html`, 39 kB, sin dependencias externas). Comprueba cadena, firma y fotos en el navegador y admite la huella publicada para compararla. Explica en lenguaje sencillo qué quedó verificado y qué no, y trae un expediente de ejemplo simulado.
5. **Captura en campo** (`/captura`, PWA instalable):
   - Foto, GPS con precisión, hora y nota.
   - SHA-256 de la foto y del registro calculados en el teléfono antes de cualquier envío.
   - Cola en IndexedDB y sincronización automática al volver la señal, con reintentos sin duplicados por `client_uuid`.
   - La sesión se mantiene sin conexión.
6. **Recepción en el servidor**. Recalcula ambos hashes, guarda la hora de recepción y conserva la hora declarada sin alterarla. Nunca descarta la captura; marca `hash_archivo_no_coincide`, `hash_registro_no_coincide`, `hora_dispositivo_en_el_futuro` o `sin_precision_gps`.
7. **Interfaz**. La línea de tiempo del área muestra origen, hora de recepción, hash y marcas. La pestaña de exportación ofrece el expediente y enlaza al verificador.
8. **Repositorio**:
   - README en español e inglés, licencia AGPL 3.0 para el código y CC BY 4.0 para documentación y formato.
   - Historial de git limpio y revisado.
   - Flujos de pruebas, búsqueda de secretos y publicación del verificador.
   - Guía y scripts de despliegue con HTTPS automático.

## Limitaciones conocidas

- La hora y la ubicación las declara el teléfono y no quedan demostradas. Así lo dicen la captura, el expediente y el verificador.
- Sin sellado de tiempo de un tercero, el administrador del servidor podría rehacer la cadena completa antes de firmar. Está previsto para el año de la beca (OpenTimestamps o RFC 3161).
- La hora de captura es el momento en que la foto entra a la aplicación, no la de la cámara (no se leen datos EXIF). Si alguien elige una foto vieja de la galería, la hora registrada será la de la selección. La fecha de modificación del archivo queda anotada en `device_info`.
- Corregir una captura crea una versión nueva sin foto adjunta; la foto queda en la versión original.
- El token de sesión dura 12 horas (`TOKEN_TTL_HOURS`). Si expira en campo, las capturas siguen guardadas y se envían después de volver a iniciar sesión.
- La demo pública usa contraseñas conocidas. El script de reinicio diario restablece sus datos.

## Fuera de alcance (trabajo del año de la beca)

- Descarga y procesamiento automático de Sentinel-2.
- Espacios por comunidad con control de quién publica qué.
- Notificaciones.
- Sellado de tiempo independiente.

## Pendiente antes del 17 de diciembre

1. Hecho: repositorio público en https://github.com/emerbox00/sat-grd.
2. Hecho: demo en https://sat-grd.onrender.com (plan gratuito de Render; se duerme y reinicia los datos).
3. Hecho: huella de la clave publicada en el README.
4. Activar GitHub Pages.
5. Probar la captura en un Android y un iPhone reales y anotar el resultado en este documento.

## Actualización 1c (diciembre de 2026)

- Clima: lluvia, temperatura y evapotranspiración diarias de Open-Meteo (reanálisis desde 1940) y pronóstico de 7 días, en la pestaña «Clima y relieve» de cada área. Sin cuenta ni clave.
- Relieve: perfil topográfico y estadísticas con Copernicus DEM GLO-90 servido por Open-Meteo. Resolución de 90 m; no reemplaza un levantamiento.
- Las fuentes implementadas (carga manual, Nominatim, catálogo STAC, Open-Meteo, Copernicus DEM) se verifican solas al arrancar el servidor, con una consulta real.
- Sin implementar: Sentinel-1 InSAR (requiere cuenta NASA Earthdata, servicio HyP3 y almacenamiento permanente), caudales y niveles del IDEAM, descarga de escenas con cuenta CDSE.
- Interfaz en tema oscuro de sala de monitoreo; el mapa base de OpenStreetMap se invierte y desatura.
- Cuatro ejemplos en lugares reales del Caribe colombiano: Puente Pumarejo, litoral de Puerto Colombia, un bloque de banano en Zona Bananera y la microcuenca del arroyo de la 84 en Barranquilla. Las geometrías del puente y del arroyo vienen de OpenStreetMap; las demás son aproximadas. Observaciones, inspecciones e imágenes siguen siendo simuladas y así se marcan; clima y relieve son datos reales consultados en vivo.
- Probado: 39 pruebas de backend (1 omitida en SQLite), 10 de frontend, los dos recorridos E2E en navegador y consultas reales a Open-Meteo desde el entorno de desarrollo.

## Análisis del pasado (diciembre de 2026)

- Cualquier área de hasta 5 km² (medidos sobre el rectángulo que la contiene) puede pedir un análisis desde 2017 con Sentinel-2 L2A de Earth Search (AWS Open Data). Corre en segundo plano, una tarea a la vez, y su avance se ve en la línea de tiempo.
- Se toma la escena menos nublada de cada mes y se calculan, solo con píxeles limpios según la capa SCL: verdor (NDVI medio), agua (MNDWI > 0), orilla (curva NDWI = 0 del cuerpo de agua mayor) y suelo desnudo (BSI > 0,1 con NDVI < 0,25).
- Umbrales de honestidad: con menos del 60 % del área despejada no se reportan verdor ni suelo; la superficie de agua exige un 95 % despejado, porque las nubes caen más sobre el mar y sesgan la cuenta. Los meses sin dato quedan vacíos.
- Cada valor queda como observación de origen Sentinel-2 con el identificador de la escena, y un recorte en color verdadero como evidencia firmada en el registro encadenado. Pedir de nuevo no repite escenas ya analizadas.
- La línea de tiempo muestra capas (orilla, verdor, agua, suelo desnudo); agua y suelo se dibujan como 100 cuadros, cada uno el 1 % del área.
- Persistencia: con `DATABASE_URL` apuntando a PostgreSQL (Neon, plan gratuito) y `FILES_IN_DB=1`, áreas, análisis y evidencias sobreviven a los reinicios de Render. La semilla es idempotente.
- Probado: 44 pruebas de backend en SQLite y en PostgreSQL 16 con PostGIS, 10 de frontend, los dos E2E, un análisis real de 24 meses en Puerto Colombia (2 min 17 s) y uno de 12 meses en el servidor público (unos 45 s).
- Sin hacer: superficie construida, corrección de marea para la orilla, análisis de áreas mayores por teselas.

## Caso principal: erosión costera en Palomino (diciembre de 2026)

- Nueva área «Litoral de Palomino» (Dibulla, La Guajira) con datos reales: 3,5 km de playa, de 1,1 km al oeste de la desembocadura del río Palomino a 2,4 km al este, frente al pueblo y la zona hotelera. Aparece primera en la lista de áreas.
- Nueve líneas de costa, una por año de 2018 a 2026, trazadas con Sentinel-2 L2A a 10 m. En 2017 no hubo ninguna escena sin nubes sobre el área. Para cada año se elige, entre las escenas de temporada seca, la de menos nubes dentro del área según la capa SCL.
- Ajustes del método respecto de Puerto Colombia: la espuma del oleaje se cuenta como mar (MNDWI con la banda B11), una apertura morfológica de 5 píxeles y una máscara del cauce evitan que la orilla se meta río arriba. El script `backend/scripts/generar_costa.py palomino` reproduce los datos.
- Resultado con los perfiles cada 50 m de la aplicación: la orilla se movió en promedio 24,9 m entre febrero de 2018 y marzo de 2026, unos 3 m por año. El indicador HID-TASA-COSTA da 2,8 ± 1,8 m/año.
- Por tramos, sin contar 300 m alrededor de la desembocadura (la boca del río se desplaza y eso no es erosión): al este del río, frente al pueblo y los hoteles, el retroceso mediano es de 22,7 m y todos los perfiles retroceden más de 10 m; el mayor, unos 41 m, está cerca de la playa del pueblo (-73,5615; 11,2572). Al oeste del río el cambio mediano es de unos 4 m, dentro del margen de error.
- Dos reglas generan alertas reales: retroceso medio mayor de 15 m (preventiva) y tasa mayor de 2 m/año (alta).
- Una instalación con la demostración ya cargada en una base persistente recibe el área de Palomino en el siguiente arranque con `DEMO_SEED=true`.
- Limitaciones: sin corrección de marea ni de oleaje; resolución de 10 m; el valor máximo de la aplicación (unos 280 m) cae en la desembocadura y no debe leerse como retroceso.
- Activado el 4 de diciembre: el servidor público usa Neon (PostgreSQL con PostGIS, plan gratuito) con `FILES_IN_DB=1`. Comprobado con un análisis del pasado real y un reinicio del servicio: las observaciones y las imágenes siguieron ahí. La migración 0005 amplió `method` y `device_info`, que PostgreSQL limitaba a 200 y 300 caracteres.

## Sitios nuevos desde CAPTURAR (diciembre de 2026)

- En CAPTURAR se puede elegir «Sitio nuevo (todavía sin área)». La foto se verifica igual que una captura normal (hash de la foto y del registro, con el área vacía en el registro canónico) y queda en la tabla `loose_captures`.
- Quien toma la foto declara la distancia a lo fotografiado: menos de 10 m, entre 10 y 30 m o más de 30 m. La aplicación recomienda tomarla a menos de 20 m si es seguro acercarse. La distancia queda en el método de la observación.
- En OBSERVAR, «Fotos de sitios nuevos» agrupa las fotos a menos de 150 m entre sí y propone un rectángulo con 50 m de margen alrededor de ellas, de 100 m de lado como mínimo. Si hay un área a menos de 100 m, sugiere agregarlas a esa área.
- Al crear el área (o elegir la cercana), cada foto pasa a ser una observación del área con su hora de captura, su hora de recepción, sus hashes y sus marcas, y la evidencia entra al registro encadenado.
- Probado: 47 pruebas de backend, los dos E2E y un recorrido en navegador de teléfono a área nueva.

## Expediente con las cinco vistas (diciembre de 2026)

- Formato 1.1: la firma cubre también una presentación (imágenes georreferenciadas, análisis de la orilla y alertas). Los expedientes 1.0 siguen verificándose.
- OBSERVAR tiene en la línea de tiempo el botón «Exportar expediente (ZIP)» y un enlace a VERIFICAR. La pestaña de informes y exportación no cambió.
- VERIFICAR, después de comprobar cadena, firma y archivos, muestra el veredicto, un resumen de certeza por vista y la misma línea de tiempo de OBSERVAR (satélite, fotos de campo, vista gráfica y cifras), construida solo con lo verificado. Una imagen que no se cargó o cuya huella no coincide no se muestra.
- El expediente de ejemplo ahora tiene las orillas y los recortes reales de Sentinel-2 de Puerto Colombia y tres fotos de campo simuladas, marcadas como tales.
- Expedientes publicados: botón «Publicar en VERIFICAR» con confirmación de revisión, copia congelada y pública, listado con buscador en VERIFICAR, enlace directo `verificador.html?expediente=…` y retiro con motivo. La carga de ZIP o expediente.json sigue igual.

## Análisis añadidos sin cuentas (diciembre 2026)

Tres análisis nuevos en "Análisis del pasado". Ninguno pide registro ni claves.

| Análisis | Fuente | Cómo se calcula | Límites conocidos |
|---|---|---|---|
| Área quemada | Sentinel-2 L2A (Earth Search) | dNBR entre dos escenas limpias seguidas: NBR previo > 0,3, caída > 0,27, NBR posterior < 0,1 y NIR posterior < 0,18; sin agua | Regla conservadora. En el incendio del cerro El Cable (Bogotá, enero 2024) solo marcó 1,5 ha: la escena previa limpia ya era del día del fuego y la posterior es de abril, cuando parte había reverdecido. Sirve para quemas grandes con imágenes cercanas en el tiempo. |
| Superficie construida | Sentinel-2 L2A | NDBI > 0, NDVI < 0,2, MNDWI < 0, BSI < 0,2; una cifra por año (mediana de al menos 3 escenas), con incertidumbre de medio rango | El suelo seco y la arena se confunden con techos. En Puerto Colombia osciló entre 38 y 46 ha por año: sirve para tendencias de varios años, no para cambios pequeños. |
| Agua con radar | Sentinel-1 RTC (Microsoft Planetary Computer, token SAS anónimo) | VV en dB bajo el umbral de Otsu, acotado entre −20 y −15 dB; una escena por mes de la órbita más frecuente | Atraviesa nubes. El mar con viento sale rugoso y no se ve como agua; el agua bajo vegetación o entre edificios tampoco. Mejor para inundaciones en tierra. |

La lectura del radar necesita `imagecodecs` (los COG de Sentinel-1 usan el predictor de coma flotante). Las colecciones c1 de Sentinel-2 empiezan en 2018, así que el selector de año empieza ahí.

## Caso piloto: Ciénaga de los Manatíes (diciembre de 2026)

- Nueva área «Ciénaga de los Manatíes» (Sabanilla, Puerto Colombia), de Punta Roca hacia el oriente, unos 2,2 × 0,9 km. Es el piloto de campo: se puede visitar para tomar fotos desde puntos fijos.
- Diez escenas Sentinel-2 L2A reales: una por año de 2018 a 2026 (temporada seca) más la del 28 de noviembre de 2026. En 2017 ninguna sirve. Solo la tesela 18PWT cubre el área completa; la 18PVT la corta.
- Tres mediciones por escena: la orilla de la barra (`scripts/generar_costa.py manaties`), el agua de la laguna sin conexión con el mar y el verdor (NDVI) de la vegetación densa que había en 2018 (`scripts/generar_manaties.py`).
- Resultados: la barra retrocedió en promedio 41,8 m entre enero de 2018 y noviembre de 2026; el 97 % de los perfiles retrocede más de 10 m y el salto mayor ocurre entre enero de 2025 y marzo de 2026, después de los oleajes de enero y febrero de 2026. El verdor de la vegetación densa de 2018 bajó de 0,79 a 0,28 y la vegetación densa de la zona del humedal pasó de 24,7 ha a entre 5 y 10 ha; el agua sin conexión con el mar pasó de unas 15 a unas 20 ha.
- Las imágenes muestran qué cambió y cuándo, no por qué; la causa del deterioro está en discusión y no se infiere de estos datos.
- Corrección: el lado del mar se decidía con la cota a 200 m de la orilla. Con una laguna detrás de la barra (cota ≈ 0 m) se elegía el lado equivocado y el retroceso salía como avance. Ahora se mira a 200, 500 y 900 m y se toma la cota más alta de cada lado. Palomino y Puerto Colombia dan los mismos resultados que antes.
