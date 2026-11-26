#!/usr/bin/env bash
# One command on a clean machine:   ./start.sh   (creates .env, starts Flagsmith with docker compose, sets up, serves)
# Creates the venv, installs deps, creates the Flagsmith project/experiments once, then serves http://localhost:8111
# WYSI_ENV=development ./start.sh   to run against the Development environment (testing, no real players).
set -euo pipefail
cd "$(dirname "$0")"
# Secrets live in .env (git-ignored). On a fresh clone create it with random values; never overwrite an existing one.
if [ ! -f .env ]; then
  rnd() { python3 -c "import secrets;print(secrets.token_urlsafe(32))"; }
  { echo "POSTGRES_PASSWORD=$(rnd)"; echo "DJANGO_SECRET_KEY=$(rnd)"; echo "WAREHOUSE_CREDENTIALS_SECRET=$(rnd)"; } > .env
  echo "created .env with random secrets"
fi
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
OWN_STACK=0; [ -z "${FLAGSMITH_URL:-}" ] && OWN_STACK=1
export FLAGSMITH_URL="${FLAGSMITH_URL:-http://localhost:${FS_PORT:-8101}/api/v1}"
FS_URL="$FLAGSMITH_URL"
FS_ROOT="${FS_URL%/api/v1}"
# Own stack: start it here if it is not already up (shared Flagsmith: FLAGSMITH_URL set, we never start anything).
if [ "$OWN_STACK" = 1 ] && ! curl -fs "$FS_ROOT/health" >/dev/null 2>&1; then
  echo "starting own Flagsmith (docker compose up -d) ..."
  docker compose up -d
fi
echo "waiting for Flagsmith on $FS_ROOT ..."
for i in $(seq 1 90); do
  curl -fs "$FS_ROOT/health" >/dev/null 2>&1 && break
  [ "$i" = 90 ] && { echo "Flagsmith did not come up. Own stack: docker compose up -d. Shared: ask the manager."; exit 1; }
  sleep 2
done
.venv/bin/python src/setup_experiment.py
exec .venv/bin/python src/server.py
