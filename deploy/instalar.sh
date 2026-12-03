#!/usr/bin/env bash
# Instala TERRASCOPE en un servidor Ubuntu 22.04/24.04 limpio, con HTTPS automático.
# Uso (como root):  bash instalar.sh  https://github.com/USUARIO/terrascope.git  [dominio]
# Si no tiene dominio, se usa <IP>.sslip.io, que apunta solo a la IP del servidor.
set -euo pipefail
REPO="${1:?Indique la URL del repositorio}"
IP=$(curl -fsS https://api.ipify.org || hostname -I | awk '{print $1}')
DOMINIO="${2:-${IP//./-}.sslip.io}"

apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -y -q docker.io docker-compose-v2 git ufw
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable

cd /opt
[ -d terrascope ] || git clone "$REPO" terrascope
cd terrascope

if [ ! -f .env ]; then
  gen() { python3 -c "import secrets;print(secrets.token_urlsafe($1))"; }
  cp .env.example .env
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$(gen 48)|" .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(gen 24)|" .env
  sed -i "s|^DEMO_PASSWORD=.*|DEMO_PASSWORD=terrascope-demo|" .env
  sed -i "s|^SIGNING_KEY_B64=.*|SIGNING_KEY_B64=$(python3 -c 'import os,base64;print(base64.b64encode(os.urandom(32)).decode())')|" .env
  sed -i "s|^ENVIRONMENT=.*|ENVIRONMENT=production|" .env
  sed -i "s|^INSTANCE_NAME=.*|INSTANCE_NAME=TERRASCOPE demostración pública|" .env
  sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=https://$DOMINIO|" .env
  sed -i "s|^VERIFIER_URL=.*|VERIFIER_URL=https://$DOMINIO/verificador.html|" .env
  sed -i "s|^CORS_ORIGINS=.*|CORS_ORIGINS=https://$DOMINIO|" .env
  sed -i "s|^VITE_BASEMAP_TILES=.*|VITE_BASEMAP_TILES=https://tile.openstreetmap.org/{z}/{x}/{y}.png|" .env
  sed -i "s|^VITE_BASEMAP_ATTRIBUTION=.*|VITE_BASEMAP_ATTRIBUTION=© colaboradores de OpenStreetMap|" .env
  echo "DOMINIO=$DOMINIO" >> .env
  chmod 600 .env
  echo ">> .env creado. Copie SIGNING_KEY_B64 a un lugar seguro fuera del servidor."
fi

docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
echo ">> Esperando a que arranque..."
for i in $(seq 1 60); do curl -fsS "https://$DOMINIO/api/health" >/dev/null 2>&1 && break; sleep 5; done
echo ">> Listo: https://$DOMINIO   (verificador: https://$DOMINIO/verificador.html)"
echo ">> Huella de la clave de firma (publíquela en el README del repositorio):"
curl -fsS "https://$DOMINIO/api/public/signing-key" | python3 -c "import sys,json;print(json.load(sys.stdin)['huella'])"
