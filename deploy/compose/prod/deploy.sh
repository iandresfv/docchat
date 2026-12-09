#!/usr/bin/env bash
# deploy.sh <version>: run DocChat <version> (1.1.0 or v1.1.0) on this host.
#
#   1. pull its images   2. back up the database   3. migrate   4. start it, wait until healthy
#
# If it does not become healthy, the version that ran before is started again. Migrations are
# not undone: if the new version changed the schema, restore the backup from step 2.
set -euo pipefail
cd "$(dirname "$0")"

version="${1:?usage: deploy.sh <version>}"
version="${version#v}"
previous="$(cat .version 2>/dev/null || true)"

at() { DOCCHAT_VERSION="$1" docker compose "${@:2}"; }

echo "Deploying $version (running: ${previous:-nothing})"
at "$version" pull --quiet
if [ -n "$previous" ]; then
  ./backup.sh "before-$version"
fi
at "$version" run --rm migrate
if at "$version" up --detach --wait --wait-timeout 180 --remove-orphans; then
  echo "$version" > .version
  docker image prune --force --filter "until=168h" > /dev/null
  echo "DocChat $version is up."
  exit 0
fi

echo "DocChat $version did not become healthy." >&2
if [ -n "$previous" ]; then
  echo "Starting $previous again." >&2
  at "$previous" up --detach --wait --wait-timeout 180 --remove-orphans || true
  echo "If $version changed the schema: ./restore.sh backups/before-$version.dump" >&2
fi
exit 1
