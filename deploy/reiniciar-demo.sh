#!/usr/bin/env bash
# Borra la base de datos y las evidencias de la demo pública y la vuelve a crear con los datos simulados.
# La clave de firma (SIGNING_KEY_B64 en .env) se conserva. Sugerido en cron, p. ej. cada día a las 3:00:
#   0 3 * * * cd /opt/terrascope && bash deploy/reiniciar-demo.sh >> /var/log/terrascope-demo.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml"
$C stop backend db
$C rm -f backend db
docker volume rm -f "$(basename "$PWD")_pgdata" "$(basename "$PWD")_storage"
$C up -d
echo "$(date -Is) demo reiniciada"
