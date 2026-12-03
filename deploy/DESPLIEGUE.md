# Despliegue de la demo pública

La demo necesita HTTPS: sin certificado, el navegador del celular no entrega el GPS ni permite instalar la aplicación de captura. Esta guía usa un servidor virtual pequeño y Caddy, que obtiene y renueva el certificado solo.

## 1. Servidor

Un servidor Ubuntu 24.04 con 2 GB de RAM y 1 vCPU alcanza (Hetzner CX22, DigitalOcean Basic o similar, entre 4 y 6 USD al mes). Los planes gratuitos que se duermen o borran la base de datos a los 30 días no sirven para una demo que evaluadores pueden abrir semanas después.

Si no tiene dominio, el script usa `<IP>.sslip.io`, un nombre gratuito que apunta a la IP del servidor y admite certificado. Si tiene dominio, cree un registro A hacia la IP antes de instalar.

## 2. Instalación

Conéctese por SSH como root y ejecute:

```bash
curl -fsSLO https://raw.githubusercontent.com/USUARIO/terrascope/main/deploy/instalar.sh
bash instalar.sh https://github.com/USUARIO/terrascope.git            # o añada su dominio al final
```

El script instala Docker, abre solo los puertos 22, 80 y 443, genera las claves en `/opt/terrascope/.env`, levanta la aplicación y muestra la huella de la clave de firma.

## 3. Después de instalar

1. Guarde `SIGNING_KEY_B64` (está en `/opt/terrascope/.env`) en un lugar seguro fuera del servidor. Sin ella, los expedientes futuros se firmarían con otra huella.
2. Publique la huella en el README del repositorio. Es lo que una autoridad compara en el verificador.
3. La demo usa usuarios con contraseña conocida (`terrascope-demo`), así que cualquiera puede escribir en ella. Programe el reinicio diario de los datos:
   ```bash
   (crontab -l 2>/dev/null; echo "0 3 * * * cd /opt/terrascope && bash deploy/reiniciar-demo.sh >> /var/log/terrascope-demo.log 2>&1") | crontab -
   ```
4. Pruebe desde un celular: abra `https://SU-DOMINIO/captura`, inicie sesión con `analista@terrascope.local`, instale la aplicación («Agregar a pantalla de inicio»), active el modo avión, capture una foto y vuelva a conectarse.

## Actualizar

```bash
cd /opt/terrascope && git pull && docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
```

## Verificador en GitHub Pages

El flujo `.github/workflows/pages.yml` publica el verificador y su expediente de ejemplo en GitHub Pages en cada cambio de `main`. Así queda en línea aunque el servidor de la demo esté caído. Actívelo en el repositorio: Settings → Pages → Source: GitHub Actions.

## Requisitos verificados y no verificados

- Verificado aquí: la configuración combinada de compose (`docker compose config`) expone solo los puertos 80 y 443, y los scripts pasan la revisión de sintaxis.
- No verificado: la instalación en un servidor real, la emisión del certificado y la versión de Docker Compose del paquete de Ubuntu (la sintaxis `!reset` necesita Compose 2.24 o superior).
