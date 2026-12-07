# Despliegue de la demo pública

La demo necesita HTTPS: sin certificado, el navegador del celular no entrega el GPS ni permite instalar la aplicación de captura. Hay dos caminos.

## Opción gratuita: Render

El archivo `render.yaml` de la raíz describe el servicio. En https://render.com, entre con su cuenta de GitHub, elija New → Blueprint, seleccione el repositorio `sat-grd` y confirme. Render construye la imagen (`deploy/render/Dockerfile`), genera `SECRET_KEY` y `SIGNING_KEY_B64` y publica la aplicación en `https://sat-grd.onrender.com` o un nombre parecido, con HTTPS incluido. No pide tarjeta para el plan gratuito.

Lo que hay que saber de este plan:

- El servicio se duerme tras 15 minutos sin visitas y tarda cerca de un minuto en despertar. La pantalla de ingreso lo advierte.
- El disco es efímero. Cada vez que se duerme, se reinicia o se vuelve a desplegar, la base SQLite se borra y la demostración simulada se carga de nuevo. Las capturas de prueba que alguien haga desaparecen al rato. Para una demo pública eso es incluso conveniente, porque nadie puede dejar basura permanente.
- La clave de firma no cambia mientras no se borre la variable `SIGNING_KEY_B64` en Render, así que la huella publicada en el README sigue valiendo.
- Un expediente descargado antes de un reinicio sigue verificándose en el verificador público, que solo necesita el archivo y la huella.

Después del primer despliegue, abra `https://<su-servicio>.onrender.com/api/public/signing-key`, copie la huella y publíquela en el README.

### Avisos por correo y tareas programadas en Render

Render gratuito bloquea los puertos SMTP y duerme el servicio sin visitas. Para que el análisis mensual envíe correos y los sellos de la cadena se pidan a diario:

1. Cree una cuenta gratuita en Brevo, verifique la dirección remitente y genere una clave de API.
2. En Render, en las variables del servicio: `MAIL_FROM` (la dirección verificada), `BREVO_API_KEY` y `CRON_TOKEN` (una cadena aleatoria larga). `MAIL_PROVIDER=brevo` ya viene en `render.yaml`.
3. En GitHub, en Settings → Secrets and variables → Actions: `SATGRD_URL` (por ejemplo `https://sat-grd.onrender.com`) y `CRON_TOKEN` con el mismo valor.
4. Pruebe el correo desde un área: «Enviarme un correo de prueba». El flujo `programador` se puede lanzar a mano desde la pestaña Actions.

## Opción estable: servidor propio

### 1. Servidor

Un servidor Ubuntu 24.04 con 2 GB de RAM y 1 vCPU alcanza (DigitalOcean Basic o similar, unos 12 USD al mes). Conserva los datos entre reinicios y no se duerme.

Si no tiene dominio, el script usa `<IP>.sslip.io`, un nombre gratuito que apunta a la IP del servidor y admite certificado. Si tiene dominio, cree un registro A hacia la IP antes de instalar.

### 2. Instalación

Conéctese por SSH como root y ejecute:

```bash
curl -fsSLO https://raw.githubusercontent.com/emerbox00/sat-grd/main/deploy/instalar.sh
bash instalar.sh https://github.com/emerbox00/sat-grd.git            # o añada su dominio al final
```

El script instala Docker, abre solo los puertos 22, 80 y 443, genera las claves en `/opt/sat-grd/.env`, levanta la aplicación y muestra la huella de la clave de firma.

### 3. Después de instalar

1. Guarde `SIGNING_KEY_B64` (está en `/opt/sat-grd/.env`) en un lugar seguro fuera del servidor. Sin ella, los expedientes futuros se firmarían con otra huella.
2. Publique la huella en el README del repositorio. Es lo que una autoridad compara en el verificador.
3. La demo usa usuarios con contraseña conocida (`satgrd-demo`), así que cualquiera puede escribir en ella. Programe el reinicio diario de los datos:
   ```bash
   (crontab -l 2>/dev/null; echo "0 3 * * * cd /opt/sat-grd && bash deploy/reiniciar-demo.sh >> /var/log/satgrd-demo.log 2>&1") | crontab -
   ```
4. Pruebe desde un celular: abra `https://SU-DOMINIO/captura`, inicie sesión con `analista@satgrd.local`, instale la aplicación («Agregar a pantalla de inicio»), active el modo avión, capture una foto y vuelva a conectarse.

## Actualizar

```bash
cd /opt/sat-grd && git pull && docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
```

## Verificador en GitHub Pages

El flujo `.github/workflows/pages.yml` publica el verificador y su expediente de ejemplo en GitHub Pages en cada cambio de `main`. Así queda en línea aunque el servidor de la demo esté caído. Actívelo en el repositorio: Settings → Pages → Source: GitHub Actions.

## Requisitos verificados y no verificados

- Verificado aquí: la configuración combinada de compose (`docker compose config`) expone solo los puertos 80 y 443, y los scripts pasan la revisión de sintaxis.
- No verificado: la instalación en un servidor real, la emisión del certificado y la versión de Docker Compose del paquete de Ubuntu (la sintaxis `!reset` necesita Compose 2.24 o superior).
