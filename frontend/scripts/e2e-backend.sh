#!/usr/bin/env bash
# The backend for the end-to-end tests (playwright.config.ts), with a throwaway PostgreSQL of its
# own: the chat routes save each working trip, its messages and the reply, so the journeys that
# chat and reload need a database. The database is the image the backend uses locally
# (backend/compose/db/compose.yaml), on a free port, with no volume; it is migrated, then the API
# runs on the port given as the first argument. The container goes when this script ends
# (Playwright stops it with SIGTERM: see gracefulShutdown in playwright.config.ts).
set -euo pipefail
port=${1:?usage: e2e-backend.sh <api-port>}
cd "$(dirname "$0")/../../backend"

image=$(sed -n 's/^ *image: *//p' compose/db/compose.yaml | head -n 1)
container=$(docker run --detach --rm --shm-size 256m \
  -e POSTGRES_USER=app -e POSTGRES_PASSWORD=app -e POSTGRES_DB=app \
  --publish 127.0.0.1::5432 "$image")
api=""
# Never stops early (errexit is off here): the container must go even when the API has exited.
stop() {
  set +e
  if [ -n "$api" ]; then
    kill "$api" 2> /dev/null
    wait "$api" 2> /dev/null
  fi
  docker stop --time 1 "$container" > /dev/null
}
trap stop EXIT
trap 'exit 143' TERM INT

db_port=$(docker port "$container" 5432/tcp | head -n 1 | sed 's/.*://')
# Over TCP, as the compose file's health check does: on first start the image runs a temporary
# socket-only server while it sets itself up.
ready=""
for _ in $(seq 60); do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U app -d app > /dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
if [ -z "$ready" ]; then
  echo "e2e-backend.sh: PostgreSQL did not become ready in 60 s" >&2
  exit 1
fi

export DATABASE_URL="postgresql+psycopg://app:app@127.0.0.1:${db_port}/app"
uv run --locked --extra db --extra maf alembic upgrade heads
uv run --locked --extra db --extra maf uvicorn app.main:app \
  --host 127.0.0.1 --port "$port" --no-access-log &
api=$!
wait "$api"
