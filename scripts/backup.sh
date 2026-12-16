#!/bin/sh
# Dump the database to backups/rand_app-<UTC stamp>.dump (pg_dump custom format) and keep the newest 14.
# Redis is not backed up: the queue is rebuilt by the reaper. Back up .env (master key) separately.
set -eu
cd "$(dirname "$0")/.."

export DOCKER_HOST="${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}"
export DOCKER_CONFIG="${DOCKER_CONFIG:-$HOME/.docker-anon}"
mkdir -p "$DOCKER_CONFIG" backups

if command -v docker-compose >/dev/null 2>&1; then COMPOSE="docker-compose"; else COMPOSE="docker compose"; fi

file="backups/rand_app-$(date -u +%Y%m%dT%H%M%SZ).dump"
$COMPOSE exec -T db pg_dump -U rand_app -d rand_app -Fc >"$file.partial"
mv "$file.partial" "$file"
echo "Backup written: $file ($(wc -c <"$file" | tr -d ' ') bytes)"

# Keep the newest 14.
ls -1t backups/rand_app-*.dump | tail -n +15 | while read -r old; do rm -f "$old"; done
