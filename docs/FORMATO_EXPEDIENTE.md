# Formato del expediente verificable (versión 1.0)

Este documento describe el formato con suficiente detalle para que cualquiera escriba su propio verificador sin usar el código de TERRASCOPE. Se publica bajo CC BY 4.0 (ver `docs/LICENSE-CC-BY-4.0.txt`).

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
terrascope-captura/1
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

## Firma

`firma.mensaje` es exactamente:

```
terrascope-expediente/1.0
area:<id del área>
generado:<generado_en>
entradas:<número de entradas>
cabeza:<hash de la última entrada>
```

`firma.firma` es la firma Ed25519 de ese texto en UTF-8, en base64. `firma.clave_publica` son los 32 bytes de la clave pública en base64. La `huella` son los primeros 32 caracteres hexadecimales en mayúscula del SHA-256 de la clave pública, agrupados de 4 en 4.

Como la firma cubre la cabeza de la cadena, cualquier cambio en una entrada invalida la firma. La firma no cubre `observaciones` (un resumen legible) ni `limites`. Un verificador no debe tomar datos de esas secciones.

## Qué demuestra y qué no

Demuestra:

- Que cada archivo es idéntico al registrado.
- Que ningún registro se cambió, se borró ni se reordenó después de entrar a la cadena.
- Que el expediente lo emitió quien tiene la clave privada correspondiente a la huella.

No demuestra:

- Que la ubicación ni la hora declaradas por el teléfono sean verdaderas.
- Que el archivo no se haya cambiado en el teléfono antes de calcular su hash.
- Que el administrador del servidor no haya rehecho la cadena completa antes de firmarla. Cubrir esto exige un sellado de tiempo de un tercero independiente, previsto como trabajo futuro.
