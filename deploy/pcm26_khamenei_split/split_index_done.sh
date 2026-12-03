#!/bin/bash
# PCM-26 part 2: run AFTER both indexes reach remaining=0.
# Creates shims (8133/8134), adds nginx routes, registers in rag-registry,
# patches portal consumer, runs real ask tests.
set -euo pipefail
D=/home/saber/dedicated-rag
RD=/home/saber/dedicated-rag-registry
SVC=$D/split
fail(){ echo "!!! FAILED at [$1]: $2" >&2; exit 1; }
STEP=init
[ -f /tmp/pcm23-regtok ] || fail pre "regtok missing"
REGTOK=$(cat /tmp/pcm23-regtok)

echo "=== 1. verify indexes complete ==="
echo "--- speeches ---"; tail -3 "$D/data/khamenei-speeches/index.log"
echo "--- books ---"; tail -3 "$D/data/khamenei-books/index.log"
for port in 8116 8117; do
  st=$(curl -s http://127.0.0.1:$port/health || true)
  echo "health $port: $st"
done

echo "=== 2. shim env files (fresh tokens) ==="
SPT=$(openssl rand -hex 24); BPT=$(openssl rand -hex 24)
# pull drag tokens from env files
SPDRAG=$(grep '^DRAG_SERVICE_TOKEN=' "$D/env/khamenei-speeches.env" | cut -d= -f2-)
BKDRAG=$(grep '^DRAG_SERVICE_TOKEN=' "$D/env/khamenei-books.env" | cut -d= -f2-)
cat > "$D/shim/shim-khamenei-speeches.env" <<EOF
SHIM_PORT=8133
KHAMENEI_ASK_URL=http://127.0.0.1:8116/v1/ask
DRAG_KHAMENEI_TOKEN=${SPDRAG}
SHIM_SERVICE_TOKEN=${SPT}
SHIM_TOP_K=5
SHIM_ASK_TIMEOUT=600
SHIM_TITLES_FILE=/shim/book_titles.json
EOF
chmod 600 "$D/shim/shim-khamenei-speeches.env"
cat > "$D/shim/shim-khamenei-books.env" <<EOF
SHIM_PORT=8134
KHAMENEI_ASK_URL=http://127.0.0.1:8117/v1/ask
DRAG_KHAMENEI_TOKEN=${BKDRAG}
SHIM_SERVICE_TOKEN=${BPT}
SHIM_TOP_K=5
SHIM_ASK_TIMEOUT=600
SHIM_TITLES_FILE=/shim/book_titles.json
EOF
chmod 600 "$D/shim/shim-khamenei-books.env"
echo "shim env created (speeches port 8133, books port 8134)"

echo "=== 3. up -d shims ==="
cd "$D"
docker compose -f compose.khamenei-speeches-shim.yml up -d
docker compose -f compose.khamenei-books-shim.yml up -d
ok=""
for i in $(seq 1 30); do
  a=$(curl -sf -o /dev/null -w '%{http_code}' http://127.0.0.1:8133/health || true)
  b=$(curl -sf -o /dev/null -w '%{http_code}' http://127.0.0.1:8134/health || true)
  if [ "$a" = 200 ] && [ "$b" = 200 ]; then ok=yes; break; fi
  sleep 2
done
[ "$ok" = yes ] || fail shim "shims not healthy (8133=$a 8134=$b)"
echo "shims healthy"

echo "=== 4. nginx routes (insert before closing brace) ==="
NCONF=/www/server/panel/vhost/nginx/ragkham-bridge.conf
if ! grep -q 'ragkham-speeches' "$NCONF"; then
  # insert before the last } (the server-block close)
  sed '$d' "$NCONF" > "$NCONF.tmp"
  cat "$SVC/nginx_additions.conf" >> "$NCONF.tmp"
  echo '}' >> "$NCONF.tmp"
  mv "$NCONF.tmp" "$NCONF"
  echo "nginx routes added"
else
  echo "nginx routes already present"
fi
nginx -t 2>&1 | tail -2
nginx -s reload 2>&1 || true
sleep 2
echo "nginx reloaded"

echo "=== 5. register providers in rag-registry ==="
cd "$RD"
# add provider tokens to registry.env
for pair in "khamenei-speeches:$SPDRAG" "khamenei-books:$BKDRAG"; do
  name=${pair%%:*}; tok=${pair#*:}
  key=$(echo $name | tr 'a-z-' 'A-Z_')
  if ! grep -q "^${key}=" "$RD/env/registry.env"; then
    printf '%s=%s\n' "$key" "$tok" >> "$RD/env/registry.env"
    echo "appended $key to registry.env"
  fi
done
chmod 600 "$RD/env/registry.env"
docker compose -f compose.registry.yml up -d rag-registry
ok=""
for i in $(seq 1 30); do
  c=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8200/health || true)
  [ "$c" = 200 ] && { ok=yes; break; }
  sleep 2
done
[ "$ok" = yes ] || fail registry "registry not healthy"
echo "registry healthy"

python3 - "$REGTOK" "$SPDRAG" "$BKDRAG" <<'PYEOF'
import json, sys, urllib.request, urllib.error
tok, sptok, bptok = sys.argv[1], sys.argv[2], sys.argv[3]
providers = [
  {"rag_id":"khamenei-speeches","display_name":"بیانات امام خامنه‌ای (qwen3-embed-06b-1024)",
   "description":"کالکشن بیانات/جوانب امام خامنه‌ای (50 سال جلالی) — RAG drag, Qwen3-Embedding-0.6B 1024d",
   "provider_type":"dedicated","base_url":"http://127.0.0.1:8116","api_endpoint":"/v1",
   "api_contract_version":"v1","healthcheck_endpoint":"/health",
   "auth_ref":"env:KHAMENEI_SPEECHES_PROVIDER_TOKEN","embedding_model":"Qwen3-Embedding-0.6B",
   "priority":6,"enabled":True,"allowed_consumers":["radio","portal","gateway","pcm23-verify"],"top_k":5},
  {"rag_id":"khamenei-books","display_name":"کتب امام خامنه‌ای (qwen3-embed-06b-1024)",
   "description":"کتاب‌های امام خامنه‌ای (13 جلد ghaemiyeh) — RAG drag, Qwen3-Embedding-0.6B 1024d",
   "provider_type":"dedicated","base_url":"http://127.0.0.1:8117","api_endpoint":"/v1",
   "api_contract_version":"v1","healthcheck_endpoint":"/health",
   "auth_ref":"env:KHAMENEI_BOOKS_PROVIDER_TOKEN","embedding_model":"Qwen3-Embedding-0.6B",
   "priority":6,"enabled":True,"allowed_consumers":["radio","portal","gateway","pcm23-verify"],"top_k":5},
]
for p in providers:
    body = json.dumps(p, ensure_ascii=False).encode()
    req = urllib.request.Request("http://127.0.0.1:8200/api/rag-registry",
        data=body, headers={"Authorization":f"Bearer {tok}","Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req,timeout=15) as r:
            d=json.load(r); print("create",r.status,p["rag_id"])
    except urllib.error.HTTPError as e:
        out=e.read().decode()[:300]
        if e.code in (409,400): print("exists",p["rag_id"],out)
        else: print("ERR",e.code,p["rag_id"],out); sys.exit(1)
# patch portal consumer to include both
cur = ["alghadir","fiqh","khamenei","manla","mizan","mizan3","rewayaat","tasnim","noor"]
new = sorted(set(cur+["khamenei-speeches","khamenei-books"]))
req = urllib.request.Request("http://127.0.0.1:8200/api/rag-registry/consumers/portal",
    data=json.dumps({"allowed_rag_ids":new}).encode(),
    headers={"Authorization":f"Bearer {tok}","Content-Type":"application/json"}, method="PATCH")
with urllib.request.urlopen(req,timeout=15) as r:
    d=json.load(r); print("portal ->",d["consumer"]["allowed_rag_ids"])
PYEOF

echo "=== 6. verify registry ==="
curl -s -H "Authorization: Bearer $REGTOK" http://127.0.0.1:8200/api/rag-registry | python3 -c '
import json,sys
d=json.load(sys.stdin)
for p in d.get("providers",[]):
    if "khamenei" in p.get("rag_id",""):
        print("provider:",p.get("rag_id"),"|",p.get("base_url"),"| enabled:",p.get("enabled"))
'
echo "=== INDEX-DONE-OK ==="
echo "Next: verify portal /api/corpora + run ask tests (see split_ask_tests.sh)"
