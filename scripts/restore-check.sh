#!/bin/sh
# Prove a dump restores: load it into a scratch database, compare the Alembic revision and every
# table's row count with the live database, then drop the scratch database. Never touches the live one.
#   sh scripts/restore-check.sh backups/rand_app-<stamp>.dump
set -eu
cd "$(dirname "$0")/.."

dump="${1:?usage: restore-check.sh <dump file>}"
[ -f "$dump" ] || { echo "No such file: $dump" >&2; exit 2; }

export DOCKER_HOST="${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}"
export DOCKER_CONFIG="${DOCKER_CONFIG:-$HOME/.docker-anon}"
mkdir -p "$DOCKER_CONFIG"
if command -v docker-compose >/dev/null 2>&1; then COMPOSE="docker-compose"; else COMPOSE="docker compose"; fi

LIVE=rand_app
SCRATCH=rand_app_restore
[ "$SCRATCH" != "$LIVE" ] || exit 3
psql_live() { $COMPOSE exec -T db psql -U rand_app -d "$LIVE" -tA -c "$1"; }
psql_scratch() { $COMPOSE exec -T db psql -U rand_app -d "$SCRATCH" -tA -c "$1"; }

counts_sql="select string_agg(relname || '=' || (xpath('/row/c/text()', query_to_xml('select count(*) as c from public.' || quote_ident(relname), false, true, '')))[1]::text, ',' order by relname) from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r'"

cleanup() { $COMPOSE exec -T db psql -U rand_app -d postgres -c "drop database if exists $SCRATCH" >/dev/null; }
trap cleanup EXIT

cleanup
$COMPOSE exec -T db psql -U rand_app -d postgres -c "create database $SCRATCH" >/dev/null
$COMPOSE exec -T db pg_restore -U rand_app -d "$SCRATCH" --no-owner --exit-on-error <"$dump"

live_rev=$(psql_live "select version_num from alembic_version")
back_rev=$(psql_scratch "select version_num from alembic_version")
live_counts=$(psql_live "$counts_sql")
back_counts=$(psql_scratch "$counts_sql")

echo "Revision: live=$live_rev restored=$back_rev"
if [ "$live_rev" != "$back_rev" ]; then echo "FAIL: revisions differ" >&2; exit 1; fi
if [ "$live_counts" != "$back_counts" ]; then
  echo "Row counts differ (rows written after the dump are expected on a busy system):" >&2
  echo "live:     $live_counts" >&2
  echo "restored: $back_counts" >&2
  exit 1
fi
echo "OK: restored $(echo "$back_counts" | tr ',' '\n' | wc -l | tr -d ' ') tables, revision and row counts match."
