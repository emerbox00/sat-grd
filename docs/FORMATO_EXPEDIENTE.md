# Formato del expediente verificable (versión 1.6)

Este documento describe el formato con suficiente detalle para que cualquiera escriba su propio verificador sin usar el código de SAT-GRD. Se publica bajo CC BY 4.0 (ver `docs/LICENSE-CC-BY-4.0.txt`).

## Archivos

Un expediente se entrega como ZIP con:

- `expediente.json`: el documento verificable.
- `evidencias/<12 primeros caracteres del SHA-256>_<nombre original>`: las fotografías y demás archivos.
- `expediente.pdf`: una versión legible. No forma parte de la prueba.
- `LEEME.txt`: instrucciones breves.

## Cadena de registros

`cadena.entradas` es una lista ordenada. Cada entrada tiene:

| Campo | Contenido |
|---|---|
| `secuencia` | 1, 2, 3… sin huecos |
| `tipo` | `area_creada`, `area_editada`, `observacion` o `evidencia` |
| `contenido` | Texto JSON canónico (claves ordenadas, sin espacios, UTF-8, caracteres no ASCII sin escapar) |
| `hash_anterior` | `hash` de la entrada anterior; la primera usa 64 ceros |
| `hash` | `SHA-256(hash_anterior + "\n" + contenido)` en hexadecimal minúscula |

Un verificador debe resumir el texto de `contenido` tal como viene, sin volver a serializarlo. Así no importan las diferencias entre lenguajes al escribir números decimales.

Las observaciones nunca se sobrescriben. Una corrección es una entrada `observacion` nueva con `version` mayor y `reemplaza_a` igual al identificador de la versión corregida.

Una entrada `evidencia` contiene `sha256` (calculado por el servidor al recibir el archivo), `sha256_dispositivo` (calculado por el teléfono al capturar, o `null` si el archivo no vino de la captura en campo) y `hash_coincide`.

Cada observación incluye `fecha_captura` (declarada por quien registra; en la captura en campo, el reloj del teléfono), `fecha_recepcion` (reloj del servidor), `origen` (`web`, `csv`, `captura_campo` o `demo`) y `marcas_integridad`:

- `hash_archivo_no_coincide`: el archivo recibido no es el que el teléfono resumió.
- `hash_registro_no_coincide`: la hora, la ubicación o la nota cambiaron entre el teléfono y el servidor.
- `hora_dispositivo_en_el_futuro`: el reloj del teléfono iba adelantado más de 5 minutos.
- `sin_precision_gps`: el teléfono no informó la precisión del GPS.

Los registros anteriores a la existencia de la cadena llevan `"registro_retroactivo": true`.

## Registro canónico de la captura en campo

El teléfono resume este texto, con las líneas separadas por `\n`:

```
satgrd-captura/1
<client_uuid>
<area_id>
<captured_at en ISO 8601 con Z, tal como se envía>
<latitud con 7 decimales>
<longitud con 7 decimales>
<precisión en metros con 1 decimal, o vacío>
<SHA-256 de la foto>
<nota>
```

El servidor lo recalcula con los valores recibidos. Si no coincide, marca `hash_registro_no_coincide`.

Desde diciembre de 2026 quien toma la foto declara si es habitante o visitante del lugar. Ese dato entra en la versión 2 del registro, entre el SHA-256 de la foto y la nota:

```
satgrd-captura/2
<client_uuid>
<area_id>
<captured_at>
<latitud>
<longitud>
<precisión>
<SHA-256 de la foto>
<habitante | visitante>
<nota>
```

La versión 1 sigue aceptándose para capturas que quedaron en cola antes del cambio. En la cadena, la observación lleva `"relacion_autor": "habitante"` o `"visitante"` (solo si se declaró, para no alterar el contenido de entradas anteriores), y el método lo repite en texto. El expediente nunca incluye el nombre, el correo ni el teléfono de quien tomó la foto.

Algunas observaciones calculadas por el sistema llevan además `"detalles"`, un objeto con datos que no caben en valor y unidad: la lluvia por ventana de 3, 7 y 30 días con su umbral local (`lluvia_indice`), las estadísticas de pendiente (`pendiente_grados`) o los códigos de las señales de deslizamiento marcadas en CAPTURAR (`senales_deslizamiento`, enlazada a la foto por `captura_id`). Como `relacion_autor`, solo aparece cuando existe, así que las entradas anteriores conservan su contenido y su hash. Las señales viajan aparte de la foto firmada por el teléfono, pero la nota de la foto las nombra y esa nota sí entra en la firma.

## Firma

`firma.mensaje` es exactamente (versión 1.1):

```
satgrd-expediente/1.1
area:<id del área>
generado:<generado_en>
entradas:<número de entradas>
cabeza:<hash de la última entrada>
presentacion:<SHA-256 en hexadecimal del texto de `presentacion`>
```

En la versión 1.0 el mensaje termina en la línea `cabeza:` y no existe `presentacion`. Los verificadores aceptan las dos versiones.

### Presentación (desde 1.1)

`presentacion` es un texto JSON canónico (claves ordenadas, sin espacios, UTF-8). El verificador calcula el SHA-256 de ese texto tal cual, sin volver a serializarlo, y lo compara con la línea `presentacion:` del mensaje firmado. Trae lo que hace falta para mostrar el expediente como en OBSERVAR y no está en la cadena:

- `imagenes`: para cada observación con imagen georreferenciada, su extensión `[oeste, sur, este, norte]` en WGS 84.
- `nubosidad_pct` y `validas`: nubosidad declarada y si la observación entra en los cálculos.
- `linea_costa`: el análisis de la orilla por perfiles perpendiculares cada 50 m (cambio medio, área neta, punto más afectado, lado del mar según el modelo de elevación). Desde la versión 1.4, cada fecha trae también `perfil_m`: la distancia medida en cada perfil, en orden a lo largo de la costa (positivo = la orilla entró en tierra), con la que se dibuja la evolución de la orilla año por año.
- `alertas`: código, título, nivel, estado y fecha de cada alerta del área.

VERIFICAR arma la línea de tiempo, la vista satelital, las fotos de campo, la vista gráfica y las cifras solo con: las entradas de la cadena, esta presentación firmada y los archivos cuyo SHA-256 coincide con el registrado. Si la cadena o la firma fallan, no muestra esas vistas.

`firma.firma` es la firma Ed25519 de ese texto en UTF-8, en base64. `firma.clave_publica` son los 32 bytes de la clave pública en base64. La `huella` son los primeros 32 caracteres hexadecimales en mayúscula del SHA-256 de la clave pública, agrupados de 4 en 4.

Como la firma cubre la cabeza de la cadena, cualquier cambio en una entrada invalida la firma. Desde 1.1 también cubre `presentacion`. La firma no cubre `observaciones` (un resumen legible) ni `limites`. Un verificador no debe tomar datos de esas secciones.

## Qué demuestra y qué no

Demuestra:

- Que cada archivo es idéntico al registrado.
- Que ningún registro se cambió, se borró ni se reordenó después de entrar a la cadena.
- Que el expediente lo emitió quien tiene la clave privada correspondiente a la huella.

No demuestra:

- Que la ubicación ni la hora declaradas por el teléfono sean verdaderas.
- Que el archivo no se haya cambiado en el teléfono antes de calcular su hash.
- Que el administrador del servidor no haya rehecho la cadena completa antes de firmarla. Cubrir esto exige un sellado de tiempo de un tercero independiente, previsto como trabajo futuro.


## Expedientes publicados

Desde OBSERVAR, quien tiene rol de analista o administrador puede publicar el expediente de un área después de confirmar que revisó fotos, notas y ubicación. Publicar guarda una copia congelada del ZIP (JSON, PDF y evidencias) con su SHA-256 y la deja pública:

- `GET /api/public/expedientes?q=` lista los publicados vigentes, sin cuenta.
- `GET /api/public/expedientes/{id}/expediente.zip` descarga la copia. El servidor comprueba antes de entregarla que el archivo guardado tiene el SHA-256 con que se publicó.
- `verificador.html?expediente={id}` abre VERIFICAR, descarga esa copia y la comprueba en el navegador.

Retirar un expediente exige un motivo. Lo saca del listado y su enlace responde 410 con la fecha y el motivo; el registro de que existió queda en la auditoría. La copia publicada no cambia aunque el área reciba datos nuevos: para mostrar lo nuevo hay que publicar otra vez.

## Versión 1.2 (diciembre de 2026): expediente completo

El mensaje firmado no cambia respecto a 1.1: sigue cubriendo la cadena y el SHA-256 de `presentacion`. Lo que crece es el contenido de `presentacion`, que ahora lleva también:

| Clave | Qué contiene |
|---|---|
| `resumen` | Texto para quien decide, indicador principal y comparación «antes» (primeros años con datos, hasta dos) frente al último dato |
| `identificacion` | Lugar (Nominatim), centro, superficie, categoría, finalidad, fecha de creación |
| `exposicion` | Edificaciones, metros de vías y servicios (educación, salud, culto y comunidad, emergencias) dentro del área y a menos de 200 m, según OpenStreetMap (Overpass), con fecha de los datos y licencia ODbL. Si no responde: `estado: no_disponible` |
| `contexto` | Lluvia por año desde 2018 y extremos (Open-Meteo, reanálisis) y estadísticas de relieve (Copernicus DEM). Si no responde: `no_disponible` |
| `participacion` | Fotos de campo por habitante, visitante o sin declarar, y número de personas distintas, sin nombres |
| `fuentes` | Cada origen de datos con su número de registros, atribución, licencia y limitaciones |
| `programa` | Versión de SAT-GRD y commit de git con el que se emitió |
| `solicitud` | Lo que la comunidad solicita, escrito por el observador |

Las alertas de `presentacion` traen además tipo, descripción, valor, umbral, referencia, confianza y acción recomendada.

### Sello de tiempo

El ZIP trae `expediente.json.ots`: un sello de OpenTimestamps del archivo `expediente.json` exacto. Al emitir, solo se envía su SHA-256 a calendarios públicos (`a.pool.opentimestamps.org`, `b.pool.opentimestamps.org`, `a.pool.eternitywall.com`). En unas horas queda anclado en Bitcoin. Para los expedientes publicados, `GET /api/public/expedientes/{slug}/expediente.json.ots` devuelve el sello y, si sigue pendiente, pide la confirmación a los calendarios (como mucho una vez por hora). VERIFICAR comprueba que el sello corresponde a ese `expediente.json` y si ya está confirmado; la comprobación completa contra Bitcoin se hace en https://opentimestamps.org.

### Contenido del ZIP

`expediente.json`, `expediente.json.ots`, `expediente.pdf` (17 secciones: resumen, identificación con mapa, cronología, antes y ahora satelital, fotos de campo, mediciones e indicadores, alertas, exposición, lluvia y relieve, participación, fuentes, limitaciones, cadena de custodia, cómo verificarlo con QR, sello de tiempo, lo que se solicita y anexos), `datos/observaciones.csv`, `datos/indicadores.csv`, `datos/alertas.csv`, `datos/area.geojson`, `evidencias/` y `LEEME.txt`.

El informe técnico suelto dejó de existir: el PDF del expediente lo reemplaza.

## Versión 1.3 (diciembre de 2026): sellos de la cadena, timelapse e inspecciones

El mensaje firmado sigue igual que en 1.1 y 1.2 (cadena y SHA-256 de `presentacion`). Los expedientes 1.0, 1.1 y 1.2 se siguen verificando.

### Sellos de la cadena (`sellos_cadena`)

El sello de `expediente.json` solo prueba cuándo se emitió el expediente. Para probar desde cuándo existe cada registro, el servidor sella con OpenTimestamps la cabeza de la cadena de cada área que cambió, como mucho una vez cada `ANCHOR_MIN_HOURS` (20 por defecto). El archivo que se sella es este texto exacto, con salto de línea final:

```
satgrd-ancla/1
area:<id del área>
secuencia:<número del último registro>
cabeza:<hash de ese registro>
```

Cada elemento de `sellos_cadena` trae `secuencia`, `cabeza`, `texto`, `texto_sha256`, `ots_b64` (el archivo .ots en base64), `estado` (`pendiente` o `confirmado`), `solicitado_en`, `calendarios`, `bloque_bitcoin` y `fecha_bloque_segun_servidor`. La fecha del bloque es informativa: la consulta el servidor en un explorador público. La prueba es el .ots.

Un sello es válido si `texto` es exactamente el texto de arriba con el hash que hoy tiene el registro `secuencia` en la cadena del expediente, y si el .ots sella el SHA-256 de ese texto. Si alguien rehace la cadena después de sellarla, aunque la vuelva a enlazar bien, el hash del registro sellado cambia y el sello deja de coincidir. Los registros posteriores al último sello confirmado solo quedan protegidos por la firma y por el sello del expediente.

Los sellos no van dentro de lo firmado: se comprueban solos. Quien controla el servidor podría quitarlos de un expediente nuevo, pero no de las copias anteriores que ya circulan o están publicadas.

El ZIP trae cada sello como `sellos/cadena-NNNNNN.txt` y `sellos/cadena-NNNNNN.txt.ots`, listos para cargarlos en https://opentimestamps.org.

### Timelapse (`presentacion.timelapse`)

Si el área tiene al menos dos imágenes de satélite guardadas, el ZIP trae `timelapse/timelapse_<código>.gif` y `presentacion.timelapse` (firmada) trae `archivo`, `formato`, `sha256`, `bytes`, `fuente` y `cuadros`: la fecha, la observación y el SHA-256 de la imagen de cada cuadro. VERIFICAR comprueba que el GIF coincide con el SHA-256 firmado y que cada cuadro es una evidencia registrada en la cadena. El GIF se arma de forma determinista: con las mismas imágenes da los mismos bytes.

### Inspecciones de campo (`presentacion.inspecciones`)

Cada inspección pedida desde una alerta, con `codigo`, `alerta`, `estado`, `resultado` (`confirma`, `descarta` o `no_concluyente`), `comentario`, `punto`, `radio_m`, `fotos` (ids de las observaciones), `solicitada` y `cerrada`. Además, la cadena registra entradas de tipo `inspeccion_solicitada`, `inspeccion_resuelta` e `inspeccion_cancelada`; las fotos son capturas normales cuyo `metodo` dice a qué inspección responden.

## Versión 1.4 (diciembre de 2026): evolución de la orilla por perfiles

- `presentacion.linea_costa.series[].perfil_m`: distancia de cada perfil a la línea base, en metros, con `null` donde la orilla no se pudo medir. Con ella VERIFICAR, OBSERVAR y el PDF dibujan la posición de la orilla año por año (mediana de las fechas de cada año en cada perfil).
- Los expedientes 1.3 siguen verificándose igual; solo no muestran la gráfica de la orilla por perfiles.

## Versión 1.5 (diciembre de 2026): informe de cinco partes

La presentación firmada trae `informe`, un texto armado por reglas fijas (sin redacción automática libre) a partir de los indicadores, observaciones, alertas y exposición del área:

- `secciones`: cinco partes en este orden, cada una con `id`, `titulo` y `parrafos`: `hoy` (qué se observa hoy), `cambio` (cómo ha cambiado), `escenarios` (qué puede pasar), `expuestos` (quiénes y qué están expuestos) y `recomendaciones` (qué se recomienda). Cada párrafo lleva `texto`, `indicadores` (los códigos de los que sale) y `fuentes`.
- `recomendaciones`: lista ordenada por urgencia, cada una con `accion`, `urgencia` (`inmediata`, `prioritaria`, `programada` o `seguimiento`), `plazo`, `responsable`, `porque` e `indicadores`.
- `titulo`, `urgencia` (la mayor de las recomendaciones), `amenaza`, `metodo`, `version`, `generado` y `advertencia`.

`redaccion_humana`, si existe, es el texto que una persona agregó al informe, con `autor` y `fecha`. Va aparte para que nunca se confunda con lo que sale de los datos. Ambos quedan cubiertos por la firma, como el resto de la presentación. El PDF los imprime en la sección 1 y el verificador los muestra debajo del resumen.

Las observaciones calculadas por el sistema a diario (lluvia, caudal, oleaje, racha seca, balance de agua, focos de calor) y la exposición mensual de OpenStreetMap entran a la cadena como cualquier otra observación, con `origen: "sistema"` y sus `detalles`. Las señales de campo de todos los dominios se guardan con la variable `senales_campo` y los grupos a los que pertenecen.

## Versión 1.6 (diciembre de 2026): fuentes oficiales, población y eventos ocurridos

- `presentacion.eventos_ocurridos`: los eventos confirmados del área, con `fecha`, `tipo`, `origen` (`comunidad` o `ungrd`), `descripcion`, `personas`, `familias`, `fallecidos`, `viviendas_destruidas`, `viviendas_averiadas` y `codigo_externo` (el código de la emergencia en la UNGRD). Los eventos propuestos y los descartados no entran.
- El `informe` incluye, cuando el área los sigue, las alertas oficiales del IDEAM (deslizamientos e incendios por municipio, hidrológicas por subzona), el nivel del río en la estación del IDEAM más cercana y la población estimada de WorldPop. Estos datos entran a la cadena como observaciones de `origen: "sistema"` con las variables `alerta_ideam_deslizamiento`, `alerta_ideam_incendio`, `alerta_ideam_hidrologica`, `nivel_rio_percentil` y `poblacion_expuesta`.
- Las observaciones de agua (óptica y radar), de área quemada y de suelo desnudo traen en `geometria` el polígono de los píxeles detectados (lon/lat, simplificado), para dibujar dónde ocurrió dentro del área.
- Los expedientes 1.5 siguen verificándose igual.
