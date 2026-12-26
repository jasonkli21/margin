#!/usr/bin/env bash
set -euo pipefail
image=${IMAGE:-margin:local}
if [[ -z "${IMAGE:-}" ]]; then
  if command -v docker-buildx >/dev/null; then
    docker-buildx build --load -t "$image" .
  else
    docker build -t "$image" .
  fi
fi
id=$(docker run --rm -d --network "${SMOKE_NETWORK:-margin_default}" -p 127.0.0.1:18081:8080 \
  -e APP_ENV=local -e FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 \
  -e FIREBASE_PROJECT_ID=demo-margin -e FIREBASE_WEB_API_KEY=demo-key \
  -e DATABASE_URL=postgresql+psycopg://margin_runtime:local_runtime@db:5432/margin "$image")
trap 'docker stop "$id" >/dev/null || true' EXIT
base=http://127.0.0.1:18081
curl -fsS --retry 20 --retry-all-errors --retry-delay 1 "$base/health" | grep -q '"ok"' || { docker logs "$id"; exit 1; }
html=$(curl -fsS "$base/statements/example")
asset=$(grep -oE '/assets/[^"]+\.js' <<< "$html" | head -1)
curl -fsSI "$base$asset" | grep -i 'cache-control: .*immutable'
test "$(curl -sS -o /dev/null -w '%{http_code}' "$base/api/v1/missing")" = 404
curl -sS -D - -o /dev/null "$base/api/v1/missing" | grep -i 'application/json'
echo "Image smoke passed"
