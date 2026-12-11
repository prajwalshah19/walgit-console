#!/usr/bin/env bash
# Run on prajnode after the Walgit application has passed its health check.
set -euo pipefail
umask 077
route=${1:?Pass the Walgit Caddy fragment}
host=/home/ubuntu/caddy/Caddyfile
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup="/home/ubuntu/caddy/Caddyfile.before-walgit-$stamp"
candidate=$(mktemp)
container_candidate="/tmp/Caddyfile.walgit-$stamp"
trap 'rm -f "$candidate"; docker exec caddy rm -f "$container_candidate" >/dev/null 2>&1 || true' EXIT

docker exec caddy cat /etc/caddy/Caddyfile > "$backup"
if grep -q '^walgit\.prajwalshah\.me ' "$backup"; then
  echo 'Walgit route already exists. Inspect before replacing it.' >&2
  exit 1
fi
cp "$host" "$backup.host"
cat "$backup" > "$candidate"
printf '\n' >> "$candidate"
cat "$route" >> "$candidate"
docker cp "$candidate" "caddy:$container_candidate"
docker exec caddy caddy validate --config "$container_candidate" --adapter caddyfile
cat "$candidate" > "$host"
if ! docker exec -i caddy sh -c 'cat > /etc/caddy/Caddyfile' < "$candidate" ||
   ! docker exec caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile; then
  cat "$backup.host" > "$host"
  docker exec -i caddy sh -c 'cat > /etc/caddy/Caddyfile' < "$backup"
  docker exec caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
  exit 1
fi
echo "Route installed. Previous configuration: $backup"
