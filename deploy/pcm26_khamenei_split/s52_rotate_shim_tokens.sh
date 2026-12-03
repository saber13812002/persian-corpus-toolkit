#!/usr/bin/env bash
# s52: rotate the two khamenei shim tokens (openssl), re-create shims so the new
# token is baked into container env, then emit the new tokens BASE64 (one line) so
# they can be applied to the portal .env WITHOUT ever being printed in plaintext.
set -uo pipefail
D=/home/saber/dedicated-rag
cd "$D"

echo "=== env files exist? ==="
ls -la shim/shim-khamenei-speeches.env shim/shim-khamenei-books.env

TS=$(date +%Y%m%d-%H%M%S)
cp -v shim/shim-khamenei-speeches.env "shim/shim-khamenei-speeches.env.bak-$TS"
cp -v shim/shim-khamenei-books.env     "shim/shim-khamenei-books.env.bak-$TS"

rot() {
  local envf="$1"
  local newtok; newtok=$(openssl rand -hex 24)   # 48 hex chars
  # replace (or append) SHIM_SERVICE_TOKEN line
  if grep -qE '^SHIM_SERVICE_TOKEN=' "$envf"; then
    sed -i.bak "s|^SHIM_SERVICE_TOKEN=.*|SHIM_SERVICE_TOKEN=${newtok}|" "$envf"
  else
    printf 'SHIM_SERVICE_TOKEN=%s\n' "$newtok" >> "$envf"
  fi
  rm -f "${envf}.bak"
  echo "len=${#newtok}"
}

echo "=== rotate speeches ==="
rot shim/shim-khamenei-speeches.env
echo "=== rotate books ==="
rot shim/shim-khamenei-books.env

echo "=== re-create both shims (bakes new token into container env) ==="
docker compose -f compose.khamenei-speeches-shim.yml up -d --force-recreate 2>&1 | tail -3
docker compose -f compose.khamenei-books-shim.yml   up -d --force-recreate 2>&1 | tail -3

echo "=== wait for healthy ==="
for i in $(seq 1 30); do
  s=$(docker inspect -f '{{.State.Health.Status}}' rag-khamenei-speeches-shim 2>/dev/null)
  b=$(docker inspect -f '{{.State.Health.Status}}' rag-khamenei-books-shim 2>/dev/null)
  echo "try $i: speeches=$s books=$b"
  [ "$s" = "healthy" ] && [ "$b" = "healthy" ] && break
  sleep 3
done

echo "=== verify new token length inside containers (masked) ==="
for c in rag-khamenei-speeches-shim rag-khamenei-books-shim; do
  docker exec "$c" sh -c 'v=$SHIM_SERVICE_TOKEN; echo "'"$c"'" len=${#v} head=${v:0:6}'
done

echo "=== EMIT new tokens (BASE64) for portal apply ==="
echo -n "SPEECHES_B64="; docker exec rag-khamenei-speeches-shim printenv SHIM_SERVICE_TOKEN | tr -d '\n' | base64 -w0; echo
echo -n "BOOKS_B64=";     docker exec rag-khamenei-books-shim    printenv SHIM_SERVICE_TOKEN | tr -d '\n' | base64 -w0; echo
