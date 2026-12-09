#!/usr/bin/env bash
# update.sh: deploy the latest GitHub release when it is not the one running. Run by
# docchat-update.timer every five minutes: an unauthenticated request, well within GitHub's
# limit of 60 an hour. Nothing is pushed to this host, so it needs no inbound access.
#
# `touch .hold` pauses it (after a rollback, say); `rm .hold` resumes it. A release that failed
# to deploy is not retried on every tick: fix it, then run deploy.sh by hand.
set -euo pipefail
cd "$(dirname "$0")"

[ -f .hold ] && exit 0
repo="${DOCCHAT_REPO:-iandresfv/docchat}"
latest="$(
  curl --fail --silent --show-error --max-time 20 \
    -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/$repo/releases/latest" |
    grep -o '"tag_name": *"[^"]*"' | head -n 1 | sed -E 's/.*"([^"]+)"$/\1/'
)"
[ -n "$latest" ] || { echo "No release found for $repo." >&2; exit 1; }
version="${latest#v}"

[ "$version" = "$(cat .version 2>/dev/null || true)" ] && exit 0
[ -f ".failed-$version" ] && exit 0
./deploy.sh "$version" || { touch ".failed-$version"; exit 1; }
