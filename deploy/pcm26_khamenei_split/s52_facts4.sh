#!/usr/bin/env bash
# READ-ONLY v4: drag service token + /v1/stats + actual nginx vhost location.
set -uo pipefail
echo "=== find BT panel vhost with ragkham routes ==="
grep -rls 'ragkham-speeches\|ragkham-books' /www/server 2>/dev/null | head
echo
echo "=== /v1/stats for both instances (try common token env) ==="
for c in khamenei-speeches-rag khamenei-books-rag; do
  # discover token from container env
  T="$(docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | grep -iE 'RAG_SERVICE_TOKEN|SERVICE_TOKEN|DRAG_TOKEN|API_TOKEN' | head -1 | cut -d= -f2-)"
  echo "[$c] token_env=${T:+<set>} (len=${#T})"
  if [ -n "$T" ]; then
    echo "  stats: $(curl -s -m 10 -H "Authorization: Bearer $T" http://127.0.0.1:$([ "$c" = khamenei-speeches-rag ] && echo 8116 || echo 8117)/v1/stats 2>/dev/null | head -c 500)"
  else
    echo "  (no token env found; listing env names)"
    docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | grep -iE 'token|port|service' | sed -E 's/=(.{6}).*/=\1…/' 
  fi
done
echo
echo "=== speeches: how many chunks embedded (sqlite inside container) ==="
for c in khamenei-speeches-rag khamenei-books-rag; do
  DB="$(docker inspect "$c" --format '{{range .Mounts}}{{.Source}} {{.Destination}}{{println}}{{end}}' 2>/dev/null | grep -iE 'data|db|sqlite|volume' | head -1)"
  echo "[$c] db_mount: ${DB:-<none>}"
done
echo
echo "=== try psql-free count via container's python + sqlite (read-only) ==="
docker exec khamenei-speeches-rag sh -lc 'ls -la /data 2>/dev/null; echo ---; find / -maxdepth 4 -name "*.db" 2>/dev/null | grep -iE "drag|rag|kham|data" | head' 2>&1 | head -20
