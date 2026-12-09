#!/usr/bin/env bash
# restore.sh <dump>: replace the database with a dump taken by backup.sh. The app is stopped
# meanwhile, and everything written since the dump is lost.
set -euo pipefail
cd "$(dirname "$0")"

dump="${1:?usage: restore.sh backups/<name>.dump}"
[ -f "$dump" ] || { echo "No such file: $dump" >&2; exit 1; }
DOCCHAT_VERSION="$(cat .version)"
export DOCCHAT_VERSION

if [ "${2:-}" != "--yes" ]; then
  read -r -p "Replace the database with $dump? Type 'restore' to go on: " answer
  [ "$answer" = restore ] || exit 1
fi
docker compose stop cloudflared client api worker
docker compose exec -T postgres pg_restore -U docchat -d docchat --clean --if-exists \
  --no-owner --single-transaction < "$dump"
docker compose up --detach --wait --wait-timeout 180
echo "Restored $dump."
