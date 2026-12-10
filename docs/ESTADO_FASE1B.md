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
- Resuelto en parte el 7 de diciembre: la cadena se sella a diario con OpenTimestamps (ver «Monitoreo continuo»). Los registros posteriores al último sello confirmado siguen protegidos solo por la firma y el sello del expediente.
- La hora de captura es el momento en que la foto entra a la aplicación, no la de la cámara (no se leen datos EXIF). Si alguien elige una foto vieja de la galería, la hora registrada será la de la selección. La fecha de modificación del archivo queda anotada en `device_info`.
- Corregir una captura crea una versión nueva sin foto adjunta; la foto queda en la versión original.
- El token de sesión dura 12 horas (`TOKEN_TTL_HOURS`). Si expira en campo, las capturas siguen guardadas y se envían después de volver a iniciar sesión.
- La demo pública usa contraseñas conocidas. El script de reinicio diario restablece sus datos.

## Fuera de alcance (trabajo del año de la beca)

- Descarga y procesamiento automático de Sentinel-2.
- Espacios por comunidad con control de quién publica qué.
- Notificaciones dentro de la aplicación y por mensajería (el correo del análisis mensual y de las inspecciones ya existe).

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

## Monitoreo continuo (7 de diciembre de 2026)

Seis funciones nuevas, elegidas después de comparar SAT-GRD con Copernicus Browser, Global Forest Watch, EGMS, OPERA, Digital Earth Africa y CoMapeo. Expediente en formato 1.3 (ver `docs/FORMATO_EXPEDIENTE.md`). Migración 0010.

| Función | Qué hace | Dónde se ve |
|---|---|---|
| Alerta → inspección | Desde una alerta se pide una visita de campo (punto, radio, quién va, fecha límite). Quien tiene el rol de capturador la ve en CAPTURAR, también sin señal, con la distancia al punto. Las fotos llegan asociadas a la inspección con su distancia medida. El observador cierra: las fotos confirman o descartan la alerta (exige al menos una foto y un comentario), o la visita no fue concluyente. Solicitud y cierre quedan en la cadena. Si la persona asignada tiene correo, le llega un aviso. | OBSERVAR (alerta), CAPTURAR, expediente, VERIFICAR |
| Sellos de la cadena (OpenTimestamps) | El programador sella una vez al día la cabeza de la cadena de cada área que cambió y luego pide la confirmación en Bitcoin. El expediente trae los sellos y VERIFICAR comprueba que la cadena de hoy coincide con lo sellado. Cierra el límite «el administrador podría rehacer toda la cadena» para los registros anteriores al último sello confirmado. | OBSERVAR (línea de tiempo), PDF, VERIFICAR |
| Anomalías por estacionalidad | Compara cada mes con el mismo mes y los vecinos de otros años en el mismo sitio (mediana y MAD; \|z\| ≥ 2 inusual, ≥ 3,5 muy inusual). Cuatro indicadores nuevos (`EST-ANOM-NDVI`, `EST-ANOM-AGUA`, `EST-ANOM-AGUA-RADAR`, `EST-ANOM-SUELO`) que se activan solos cuando hay 6 mediciones o más y admiten reglas de alerta. El mismo cálculo existe en Python y en el navegador, con una prueba cruzada. | OBSERVAR y VERIFICAR (panel «¿Es normal para esta época del año?»), alertas, correo |
| Deslizador de dos fechas | En la vista satelital, «Comparar dos fechas con deslizador»: se eligen antes y después, las imágenes se alinean por coordenadas, se arrastra la cortina y se ven las orillas de ambas fechas. Avisa si las fechas son de distinta época del año. | OBSERVAR y VERIFICAR |
| Timelapse | GIF o video MP4 (H.264) con las imágenes ya registradas, con contorno del área, orilla de cada fecha, fecha y fuente. El GIF va en el ZIP del expediente con su SHA-256 y el de cada cuadro dentro de lo firmado. | OBSERVAR, expediente, VERIFICAR |
| Análisis mensual con aviso | Interruptor por persona y área («Análisis mensual automático»), solo para observador o administración. Desde el día `MONTHLY_DAY` de cada mes corre el análisis del pasado solo con lo nuevo, evalúa las anomalías y envía un correo al observador con lo nuevo, las anomalías, las alertas y las inspecciones pendientes. Botones «Revisar ahora» y «Enviarme un correo de prueba». Todo correo queda en la bandeja `notifications` aunque no se pueda enviar. | OBSERVAR (línea de tiempo), correo |

### Programador y correo

- Un hilo revisa cada `SCHEDULER_INTERVAL_MIN` minutos (30) mientras el servidor está despierto. Como Render gratuito duerme el servicio, `.github/workflows/programador.yml` lo despierta una vez al día y llama `POST /api/tareas/ejecutar` con la cabecera `X-Cron-Token`. Hace falta configurar `CRON_TOKEN` en Render y los secretos `SATGRD_URL` y `CRON_TOKEN` en GitHub.
- Render gratuito bloquea los puertos SMTP desde septiembre de 2025. Por eso el correo admite Brevo por HTTPS (`MAIL_PROVIDER=brevo`, `BREVO_API_KEY`, `MAIL_FROM`), además de SMTP para servidores propios. Sin proveedor, los avisos quedan en la bandeja de salida.

### Corrección encontrada en el camino

- `upgrade_timestamp` recorría `all_attestations()`, que devuelve pares (mensaje, atestación), y nunca lograba fusionar la confirmación de Bitcoin: los sellos de los expedientes publicados se quedaban «pendientes» para siempre. Ya recorre los sub-sellos y una prueba lo cubre.
- CAPTURAR no cargaba las áreas si se iniciaba sesión en esa misma pantalla (había que recargar). Ya las carga al entrar.

### Verificación

| Prueba | Resultado |
|---|---|
| Backend en SQLite | 75 superadas, 1 omitida (la del trigger de PostgreSQL) |
| Backend en PostgreSQL 16 + PostGIS | 76 de 76 |
| Migración 0010 en SQLite y PostgreSQL | subida, bajada y nueva subida sin errores |
| Frontend: tipos y `vite build` | sin errores |
| Frontend: `vitest` | 20 de 20, incluida la prueba cruzada Python/JavaScript de anomalías y de sellos |
| E2E existentes (`flujo_completo.py`, `captura_y_verificador.py`) | superados |
| Recorrido nuevo en Chrome | alerta → inspección asignada → foto desde un Pixel 7 emulado con GPS → cierre que confirma la alerta → ZIP con timelapse e inspección → VERIFICAR aprueba todo; deslizador, panel estacional, interruptor mensual, timelapse y MP4. Sin errores de consola. |
| Calendarios reales de OpenTimestamps | los tres aceptaron un sello de cadena y el .ots producido pasa la verificación |

### Qué no se probó

- La confirmación real en Bitcoin de un sello de cadena (tarda horas); se probó con una confirmación simulada con la librería de OpenTimestamps.
- El envío real por Brevo o SMTP: se probó con el proveedor simulado y con la bandeja de salida. Falta configurar la cuenta de Brevo y probar un correo de verdad.
- El flujo `programador.yml` en GitHub Actions y el análisis mensual en el servidor público.
- Un teléfono real atendiendo una inspección.


## Guía de uso (9 de diciembre de 2026)

- Página pública `/guia`, en español e inglés, sin necesidad de cuenta. Tiene índice lateral que marca la sección que se está leyendo (en el celular se pliega), un recorrido completo en seis pasos, una sección por módulo con capturas reales, glosario y preguntas frecuentes. El texto está en `frontend/src/guide.ts`.
- La página principal tiene ahora una sección «Cómo funciona» con cinco pasos ilustrados, antes de crear la cuenta, y enlaces a la guía.
- Cada módulo enlaza la guía: el menú de OBSERVAR, la entrada de cada módulo, CAPTURAR y VERIFICAR. Las pantallas que más dudas generan tienen un «?» que abre la guía en la sección que las explica (crear un área, analizar el pasado, comparar fechas, comparación con otros años, inspección de campo, herramientas del área, inspecciones en CAPTURAR).
- Las capturas salen de áreas con datos reales de satélite (Palomino, Manatíes, el bloque de banano) y se regeneran con `python -I e2e/capturas_guia.py <url> frontend/public/guia <zip del expediente>` cuando cambia la interfaz. No entran en la caché sin conexión de CAPTURAR.
- Términos técnicos con una «i»: al tocarla se abre ahí mismo la definición del glosario de la guía (umbral, valor de referencia, confianza, incertidumbre, NDVI, Sentinel, z de la comparación con otros años, huella SHA-256, precisión del GPS, firma y sellos). Funciona con toque y teclado, se cierra con Esc o tocando fuera, y no marca la casilla cuando está dentro de una. Las ayudas antiguas que solo aparecían al pasar el mouse usan ahora la misma «i», así que también se leen en el celular.
- Botón «Ayuda» siempre visible arriba en OBSERVAR, CAPTURAR y VERIFICAR (reemplaza los «?» sueltos). Abre un panel lateral con lo que hace la pantalla actual, qué hacer allí, las palabras técnicas que aparecen en ella y el enlace a la parte de la guía que la explica. El contenido por pantalla está en `PAGE_HELP` (`frontend/src/guide.ts`).
- La «i» se abre al pasar el cursor por encima y se cierra al retirarlo; en el celular, y con el teclado, se abre al tocarla y queda abierta hasta tocar fuera o pulsar Esc.

## Evolución año por año (9 de diciembre de 2026)

- Debajo de la vista satelital y la vista gráfica, con el ancho de ambas, la línea de tiempo muestra la evolución del fenómeno. En la orilla: una curva por año a lo largo de la costa (mediana de las imágenes del año en cada perfil cada 50 m), con el año más reciente resaltado. En los demás indicadores: el valor de cada imagen, la mediana de cada año y su rango.
- La gráfica de la orilla está a escala real por defecto (1:1: un metro hacia el mar mide lo mismo que un metro a lo largo de la costa, como en un plano) y sin suavizar. La leyenda de los años son botones: al pasar el cursor (o tocar, en el celular) se resalta la curva de ese año. El PDF la dibuja a escala real.
- La misma gráfica aparece en VERIFICAR (sale de la parte firmada del expediente) y en el PDF, sección 6. Para eso el análisis de la orilla guarda la distancia de cada perfil (`perfil_m`); el formato del expediente pasa a 1.4. El cálculo está en `frontend/src/evolution.ts` y `backend/app/services/evolution.py`, probados con el mismo archivo de ejemplo.
- Hallazgo en Palomino: la mediana de los perfiles muestra retroceso en la mayor parte de la costa, mientras que el titular, que usa el promedio, dice que la orilla está más afuera. El promedio lo arrastran los perfiles de la desembocadura del río. Pendiente decidir si el titular usa la mediana.

## Propiedad de las áreas y cambio de dominio (9 de diciembre de 2026)

- Archivar y eliminar un área lo puede hacer solo quien la creó, desde su fila en la lista de áreas (columna «Acciones», junto a «Editar») o al final de su ficha. Archivar la oculta y se puede restaurar desde «Áreas archivadas» (quien la creó ve las suyas; la administración, todas). Eliminar la borra para siempre con sus observaciones, fotos, alertas y cadena; no se permite si tiene fotos de otras personas o un expediente publicado. En PostgreSQL la cadena sigue siendo de solo anexión: la migración 0011 permite borrar sus registros únicamente dentro de la transacción que elimina esa área. La bitácora general conserva que el área existió y quién la eliminó.
- El dominio de un área se puede cambiar desde «Editar metadatos». Al cambiarlo se suman los indicadores del nuevo dominio y se conservan los anteriores. El cambio queda en la bitácora y en la cadena del área.

## Retiro de áreas de ejemplo y de prueba (10 de diciembre de 2026)

- En el servidor público todas las áreas de ejemplo (simuladas) se archivan al arrancar, aunque tengan fotos reales; ya no se restauran solas. Si la administración restaura una a mano, se respeta.
- La migración 0012 archivó una sola vez las áreas de ejemplo, «Prueba de persistencia (borrar)», «Arroyo de la 84, Barranquilla (ejemplo)» (AR-EC9913E2) y «Puente Pumarejo (ejemplo)» (AR-7A354205), con su registro en la bitácora. No se borró nada: están en «Áreas archivadas».

## Buscador, fondo del mapa y campana (10 de diciembre de 2026)

- Buscador con selector: Todo, Áreas, Lugares, Coordenadas y Alertas, cada uno con su ejemplo. Áreas y alertas aparecen mientras se escribe; los lugares (Nominatim) al pulsar «Buscar». Las coordenadas se reconocen en decimales y en grados, minutos y segundos (`frontend/src/coords.ts`, con pruebas). `GET /api/alerts` acepta `q` (código, título o área) y `limit`.
- Todos los mapas (mapa global, nueva área, ficha) tienen «Mapa base», «Mapa satélite» (Sentinel-2 cloudless 2024 de EOX, CC BY-NC-SA) y «Etiquetas». La elección se recuerda en el navegador.
- Las etiquetas pasan de CARTO, que ahora exige clave y mostraba «API KEY REQUIRED», a las capas de referencia de Esri (lugares y límites, y vías), también en la vista de cada área.
- Campana: contador blanco sobre rojo con borde, legible en los dos temas; globo al pasar el cursor; el panel ya no se cierra al mover el mouse y muestra nivel, título, área y fecha.
- El mismo buscador está en «Ubicar y delimitar» de Nueva área (lugares, coordenadas y áreas). Si se llega desde el mapa global, hereda la búsqueda: punto, extensión y nombre del lugar.
- Sugerencias de lugares mientras se escribe, desde la tercera letra, con Photon (`GET /api/geocode/sugerencias`, con caché y prioridad a lo cercano al mapa). Nominatim no permite autocompletar en su servidor público, así que «Buscar» sigue usando `/api/geocode`.
