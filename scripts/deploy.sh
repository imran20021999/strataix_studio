#!/bin/sh
# Rebuild and restart only the service(s) affected by local changes.
#
#   npm run deploy         auto-detect (frontend vs backend)
#   npm run deploy:web     force a web rebuild
#   npm run deploy:api     force an API rebuild
#   npm run deploy:all     rebuild both
#
# Only changed images are rebuilt; the database volume is never deleted.
set -eu
cd "$(dirname "$0")/.."

# Docker Desktop runs its own engine; the default CLI config references a
# credential helper that is not on PATH. Public images need no credentials, so
# talk to the Desktop socket with an isolated (credential-free) config.
export DOCKER_HOST="${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}"
export DOCKER_CONFIG="${DOCKER_CONFIG:-$HOME/.docker-anon}"
mkdir -p "$DOCKER_CONFIG"

if command -v docker-compose >/dev/null 2>&1; then
  COMPOSE="docker-compose"
else
  COMPOSE="docker compose"
fi

MARKERS=".deploy"
mkdir -p "$MARKERS"

mode="${1:-auto}"
build_api=0
build_web=0

# Files whose change requires that image to be rebuilt.
WEB_PATHS="frontend/src frontend/public frontend/index.html frontend/vite.config.ts frontend/tsconfig.json frontend/shared frontend/package.json frontend/package-lock.json docker/Dockerfile.web docker/nginx.conf .dockerignore"
API_PATHS="backend/app backend/alembic backend/alembic.ini backend/requirements.txt docker/Dockerfile.api .dockerignore"
# Orchestration changes affect both images.
DB_PATHS="docker/Dockerfile.db docker/vendor"
BOTH_PATHS="compose.yaml"

changed_since() {
  marker="$1"
  shift
  # No marker yet: assume everything needs building once.
  [ -e "$marker" ] || return 0
  for path in "$@"; do
    [ -e "$path" ] || continue
    if [ -d "$path" ]; then
      if find "$path" -type f -newer "$marker" -print -quit 2>/dev/null | grep -q .; then
        return 0
      fi
    else
      if [ "$path" -nt "$marker" ]; then
        return 0
      fi
    fi
  done
  return 1
}

case "$mode" in
  api) build_api=1 ;;
  web) build_web=1 ;;
  all) build_api=1; build_web=1 ;;
  auto)
    changed_since "$MARKERS/web" $WEB_PATHS && build_web=1
    changed_since "$MARKERS/api" $API_PATHS && build_api=1
    if changed_since "$MARKERS/both" $BOTH_PATHS; then
      build_api=1
      build_web=1
    fi
    ;;
  *)
    echo "usage: $0 [auto|web|api|all]" >&2
    exit 2
    ;;
esac

if [ "$build_api" = 0 ] && [ "$build_web" = 0 ] && ! changed_since "$MARKERS/db" $DB_PATHS; then
  echo "Nothing to rebuild — web and api are current."
  exit 0
fi

# The db image only rebuilds when its Dockerfile or vendored extension changes (data is kept).
if changed_since "$MARKERS/db" $DB_PATHS; then
  echo "→ db image changed — rebuilding db"
  $COMPOSE build db
  $COMPOSE up -d --no-deps db
  touch "$MARKERS/db"
fi
$COMPOSE up -d db redis >/dev/null

if [ "$build_api" = 1 ]; then
  echo "→ api changed — rebuilding api"
  $COMPOSE build migrate
  $COMPOSE run --rm --no-deps migrate
  $COMPOSE up -d --no-deps api worker
  touch "$MARKERS/api"
else
  echo "· api unchanged"
fi

if [ "$build_web" = 1 ]; then
  echo "→ web changed — rebuilding web"
  $COMPOSE build web
  $COMPOSE up -d --no-deps web
  touch "$MARKERS/web"
else
  echo "· web unchanged"
fi

if [ "$build_api" = 1 ] || [ "$build_web" = 1 ]; then
  touch "$MARKERS/both"
fi

echo "Deployed → http://localhost:8080"
$COMPOSE ps
