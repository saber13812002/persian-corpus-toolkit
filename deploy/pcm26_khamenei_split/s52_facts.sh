#!/usr/bin/env bash
# READ-ONLY: gather s52 facts needed to hand the portal the correct model->url/token wiring.
set -uo pipefail
echo "=== s52: shim containers + ports ==="
docker ps --format '{{.Names}}\t{{.Ports}}' 2>/dev/null | grep -iE 'kham|shim' || echo "(none matched)"
echo
echo "--- shim env (tokens masked; show PORT/TARGET/collection) ---"
for c in rag-khamenei-speeches-shim rag-khamenei-books-shim; do
  echo "[$c]"
  docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null \
    | grep -iE 'SHIM_PORT|TARGET|8116|8117|8106|COLLECTION' \
    | sed -E 's/(TOKEN=).*/\1<set>/'
  echo
done
echo "=== s52 registry: khamenei* providers (name/base_url/auth_ref) ==="
TOK="$(cat /tmp/pcm23-regtok 2>/dev/null)"
if [ -n "$TOK" ]; then
  curl -s -H "Authorization: Bearer $TOK" http://127.0.0.1:8200/api/rag-registry/providers 2>/dev/null \
  | python3 -c 'import sys,json
try:
    d=json.load(sys.stdin)
except Exception as e:
    print("REGISTRY_PARSE_ERR", e); raise SystemExit
items=d if isinstance(d,list) else (d.get("providers") or d.get("items") or [])
for p in items:
    n=str(p.get("name",""))
    if n.startswith("khamenei"):
        print(n, "->", p.get("base_url"), "| auth_ref:", p.get("auth_ref"), "| enabled:", p.get("enabled"))' 2>/dev/null
else
  echo "(no /tmp/pcm23-regtok)"
fi
echo
echo "=== s52 nginx bridge: ragkham routes ==="
grep -nE 'ragkham-speeches|ragkham-books|ragkham[^-]|proxy_pass' /etc/nginx/conf.d/ragkham-bridge.conf 2>/dev/null | head -20
echo
echo "=== speeches index progress (tail) ==="
docker logs rag-khamenei-speeches 2>&1 | tail -4
echo
echo "=== books index status (tail) ==="
docker logs rag-khamenei-books 2>&1 | tail -4
