# SAT-GRD

[English version](README.en.md) · Antes se llamaba TERRASCOPE.

SAT-GRD es una herramienta de código abierto para que las comunidades del Caribe colombiano vigilen por su cuenta su territorio y la infraestructura pública que las afecta: erosión costera, ciénagas, vías y canales sin mantenimiento. La comunidad registra fotos y mediciones, las conserva en un historial que no se puede reescribir en silencio y puede presentarlas ante una autoridad en un expediente que esa autoridad comprueba por sí misma, sin depender de quien lo produjo.

## Demostración pública

https://sat-grd.onrender.com. El verificador no pide cuenta: https://sat-grd.onrender.com/verificador.html («Probar con un expediente de ejemplo»). Para recorrer OBSERVAR sin cuenta, en modo de solo lectura: https://sat-grd.onrender.com/revisar. Las fotos de campo aparecen ahí cuando alguien las revisó y publicó el expediente del área. Para crear áreas o tomar fotos, cada persona crea una cuenta gratuita con su correo en https://sat-grd.onrender.com/registro. Las cuentas de demostración con contraseña conocida están desactivadas en el servidor público; se activan en local con `DEMO_ACCOUNTS=1`. La aplicación de captura está en https://sat-grd.onrender.com/captura.

Las series de Palomino, Puerto Colombia y la Ciénaga de los Manatíes se midieron con imágenes reales de Sentinel-2. El expediente de ejemplo del verificador combina imágenes satelitales reales con tres fotos de campo simuladas, marcadas como tales.

Corre en el plan gratuito de Render: se duerme tras 15 minutos sin visitas, y tarda cerca de un minuto en despertar. Los datos se guardan en una base PostgreSQL aparte y se conservan.

Huella de la clave con la que esta demo firma los expedientes: `F6A9 5961 A5B3 2A2E 50AA F6C0 2710 603F`. Compárela con la que muestra el verificador.

Guía de uso, en español e inglés y con capturas de pantalla: https://sat-grd.onrender.com/guia

## Qué hace hoy

- **Captura en campo desde el celular, sin señal.** Foto, posición GPS, fecha, hora y una nota corta, asociadas a un área. El teléfono calcula el SHA-256 de la foto en el momento de la captura. Todo queda guardado en el teléfono y se envía cuando vuelve la conexión. Es una aplicación web instalable (PWA), sin tiendas de aplicaciones.
- **Historial verificable.** Cada área tiene una cadena de registros: cada uno incluye el hash del anterior. Las correcciones crean una versión nueva y la original se conserva. En PostgreSQL la base de datos rechaza cambios y borrados en esa cadena.
- **Expediente por área.** Un ZIP con `expediente.json` firmado (Ed25519), las fotos y un PDF legible. Incluye cada observación con su hash, origen, fecha de captura, fecha de recepción e historial de versiones. El formato está documentado en [docs/FORMATO_EXPEDIENTE.md](docs/FORMATO_EXPEDIENTE.md).
- **Verificador público.** Una página sin inicio de sesión donde cualquiera carga el expediente y las fotos. El verificador comprueba hashes, cadena y firma dentro del navegador, sin enviar nada a ningún servidor, y explica en lenguaje sencillo qué quedó verificado y qué no.
- **Del satélite al campo.** Desde una alerta se pide una inspección: alguien de la comunidad la ve en la aplicación de captura, va al sitio y sus fotos confirman o descartan la alerta. Todo queda en la cadena.
- **¿Es normal para esta época del año?** Cada mes se compara con los mismos meses de otros años en el mismo sitio. Las anomalías pueden disparar alertas.
- **Análisis mensual automático con aviso por correo**, que cada observador activa o desactiva por área.
- **Deslizador de dos fechas y timelapse** (GIF o video) con las imágenes ya registradas; el timelapse también va en el expediente con su huella.
- **Plataforma de monitoreo (Fase 1).** Mapa, áreas, indicadores con incertidumbre, comparación de fechas, alertas por reglas, planes de acción e informes.

## Lo que el sistema no prueba

Una foto cuyo hash coincide demuestra que el archivo no se alteró después de que se calculó ese hash. No demuestra que la ubicación GPS ni la hora del teléfono sean verdaderas, ni que la foto muestre lo que dice la nota. La cadena de cada área se sella una vez al día en Bitcoin con OpenTimestamps: los registros anteriores al último sello confirmado no se pueden rehacer sin que se note. Los registros posteriores solo los protegen la firma y el sello del expediente, y quien controla el servidor podría quitar los sellos de un expediente nuevo (no de las copias que ya circulan). Una anomalía estacional dice que un valor es raro para la época, no por qué cambió. El verificador y el expediente dicen todo esto de forma explícita.

## Qué es real y qué está simulado

Con `DEMO_SEED=true` la instalación crea tres usuarios de prueba y seis áreas en lugares reales.

- **Con mediciones reales de Sentinel-2:** Ciénaga de los Manatíes, Litoral de Palomino, Litoral de Puerto Colombia y un bloque de banano en la Zona Bananera.
- **Con observaciones simuladas:** Puente Pumarejo y Arroyo de la 84. La interfaz, los CSV, los PDF y los expedientes las marcan como simuladas. En el servidor público están archivadas.

El expediente de ejemplo del verificador está marcado como simulado y firmado con una clave de demostración: sus imágenes de Sentinel-2 son reales y sus tres fotos de campo son simuladas.

El sistema descarga y procesa imágenes abiertas de Sentinel-2 y Sentinel-1 cuando se pide un análisis del pasado de un área. Las mediciones de orilla no corrigen marea ni oleaje: diferencias menores de unos 10 a 15 m pueden deberse a eso.

## Instalación con Docker

```bash
cp .env.example .env    # complete SECRET_KEY, POSTGRES_PASSWORD, DEMO_PASSWORD y SIGNING_KEY_B64
docker compose up --build
```

Aplicación en http://localhost:8080, verificador en http://localhost:8080/verificador.html y API en http://localhost:8000/docs.

La captura en campo necesita HTTPS para usar el GPS y la cámara en un celular. En `localhost` funciona para pruebas. Para un servidor público siga [deploy/DESPLIEGUE.md](deploy/DESPLIEGUE.md), que instala la aplicación con certificado automático.

## Instalación sin Docker

Requisitos: Python 3.12 o superior y Node 20 o superior. PostgreSQL con PostGIS es opcional; sin él se usa SQLite.

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))")
alembic upgrade head
python -m app.seed --demo
uvicorn app.main:app --port 8000

cd ../frontend && npm ci && npm run dev    # http://localhost:5173
```

## Pruebas

```bash
cd backend && pytest -q                                   # 76 pruebas (una se omite en SQLite)
TEST_DATABASE_URL=postgresql+psycopg://... pytest -q       # las mismas contra PostGIS
cd frontend && npm test && npm run build                  # unitarias, verificación cruzada Python/JS, tipos
python e2e/flujo_completo.py                              # flujo de monitoreo completo en Chrome
python e2e/captura_y_verificador.py                       # captura sin conexión en móvil emulado y verificador
```

## Licencia

El código se publica bajo la [GNU Affero General Public License 3.0](LICENSE): cualquiera puede usarlo, estudiarlo y modificarlo, y quien ofrezca una versión modificada como servicio en línea debe publicar sus cambios. La documentación y el formato del expediente se publican bajo [CC BY 4.0](docs/LICENSE-CC-BY-4.0.txt), para que otros puedan escribir verificadores compatibles.

## Estado

El detalle de lo implementado, lo verificado y lo pendiente está en [docs/ESTADO_FASE1B.md](docs/ESTADO_FASE1B.md).
