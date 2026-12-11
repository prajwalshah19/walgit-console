#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
project_dir="$(pwd -P)"
state_dir="$project_dir/.walgit"
mkdir -p "$state_dir/socket"
if [ ! -f "$state_dir/postgres/PG_VERSION" ]; then
  initdb -D "$state_dir/postgres" -U walgit -A trust --encoding=UTF8 --no-locale >/dev/null
fi
if ! pg_ctl -D "$state_dir/postgres" status >/dev/null; then
  pg_ctl -D "$state_dir/postgres" -l "$state_dir/postgres.log" -o "-k '$state_dir/socket' -c listen_addresses=''" -w start
fi
if ! psql -h "$state_dir/socket" -U walgit -d postgres -Atc "SELECT datname FROM pg_database WHERE datname='walgit'" | grep -qx walgit; then
  createdb -h "$state_dir/socket" -U walgit walgit
fi
backend/.venv/bin/python backend/db.py
(cd frontend && bun run build)
exec backend/.venv/bin/uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8348
