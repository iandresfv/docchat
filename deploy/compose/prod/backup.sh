#!/usr/bin/env bash
# backup.sh [name]: dump the database to backups/<name>.dump (default: daily-<UTC date>). Keeps
# the seven newest daily dumps and the three newest taken before a deploy.
#
# The uploaded PDFs are not in it: they live in the `storage` volume. A restored database lists
# PDFs whose files are gone only if the volume was lost too.
set -euo pipefail
cd "$(dirname "$0")"

DOCCHAT_VERSION="$(cat .version)"
export DOCCHAT_VERSION
name="${1:-daily-$(date -u +%F)}"
mkdir -p backups
docker compose exec -T postgres pg_dump -U docchat -d docchat --format=custom \
  > "backups/$name.dump.partial"
mv "backups/$name.dump.partial" "backups/$name.dump"
chmod 600 "backups/$name.dump"

# keep_newest <count> <file>…: delete all but the <count> most recently written. The names
# are this script's own, so ls is safe here.
keep_newest() {
  local count=$1
  shift
  [ "$#" -gt "$count" ] || return 0
  # shellcheck disable=SC2012
  ls -1t -- "$@" | tail -n +"$((count + 1))" | while read -r file; do rm -- "$file"; done
}
shopt -s nullglob
keep_newest 7 backups/daily-*.dump
keep_newest 3 backups/before-*.dump
echo "backups/$name.dump"
