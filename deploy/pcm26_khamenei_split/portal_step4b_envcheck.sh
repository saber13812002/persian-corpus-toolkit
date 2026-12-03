#!/usr/bin/env bash
# STEP 4b (portal host llm): inspect the EXACT runtime env values (masked) for the
# three khamenei tokens inside ragportal_api, and compare against .env on disk.
set -uo pipefail
P=/home/saber/saberprojects/rag-portal
cd "$P"

mask() { local v="$1"; local n=${#v}; echo "len=$n head=${v:0:6}"; }

echo "=== .env on disk (masked) ==="
for k in RAGTOK_KHAMENEI RAGTOK_KHAMENEI_SPEECHES RAGTOK_KHAMENEI_BOOKS; do
  val=$(grep -E "^${k}=" .env | head -n1 | cut -d= -f2-)
  printf '%s : %s\n' "$k" "$(mask "$val")"
done

echo
echo "=== container runtime env (masked) ==="
for k in RAGTOK_KHAMENEI RAGTOK_KHAMENEI_SPEECHES RAGTOK_KHAMENEI_BOOKS; do
  val=$(docker exec ragportal_api printenv "$k" 2>/dev/null | tr -d '\n')
  if [ -z "$val" ]; then printf '%s : <UNSET IN CONTAINER>\n' "$k"
  else printf '%s : %s\n' "$k" "$(mask "$val")"; fi
done

echo
echo "=== docker compose config -> resolved env (masked) ==="
docker compose config 2>/dev/null | grep -E 'RAGTOK_KHAMENEI' | sed -E 's/(-[[:space:]]*)(RAGTOK_KHAMENEI[A-Z_]*)=(.{6}).*/\1\2=\3.../' 

echo
echo "=== compose env_file? (is .env auto-loaded?) ==="
grep -n 'env_file' docker-compose.yml || echo "(no env_file directive)"
