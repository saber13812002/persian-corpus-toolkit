#!/bin/bash
# PCM-26: register both providers in rag-registry + patch portal consumer (steps 5-6 of split_index_done.sh)
set -euo pipefail
D=/home/saber/dedicated-rag
RD=/home/saber/dedicated-rag-registry
SVC=$D/split
[ -f /tmp/pcm23-regtok ] || { echo "regtok missing" >&2; exit 1; }
REGTOK=$(cat /tmp/pcm23-regtok)

SPDRAG=$(grep '^DRAG_SERVICE_TOKEN=' "$D/env/khamenei-speeches.env" | cut -d= -f2-)
BKDRAG=$(grep '^DRAG_SERVICE_TOKEN=' "$D/env/khamenei-books.env" | cut -d= -f2-)

cd "$RD"
for pair in "khamenei-speeches:$SPDRAG" "khamenei-books:$BKDRAG"; do
  name=${pair%%:*}; tok=${pair#*:}
  key=$(echo $name | tr 'a-z-' 'A-Z_')
  if ! grep -q "^${key}=" "$RD/env/registry.env"; then
    printf '%s=%s\n' "$key" "$tok" >> "$RD/env/registry.env"
    echo "appended $key to registry.env"
  else
    echo "$key already in registry.env"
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
[ "$ok" = yes ] || { echo "registry not healthy" >&2; exit 1; }
echo "registry healthy"

python3 - "$REGTOK" "$SPDRAG" "$BKDRAG" <<'PYEOF'
import json, sys, urllib.request, urllib.error
tok, sptok, bptok = sys.argv[1], sys.argv[2], sys.argv[3]
providers = [
  {"rag_id":"khamenei-speeches","display_name":"\u0628\u06cc\u0627\u0646\u0627\u062a \u0627\u0645\u0627\u0645 \u062e\u0627\u0645\u0646\u0647\u200c\u0627\u06cc (qwen3-embed-06b-1024)",
   "description":"\u06a9\u0627\u0644\u06a9\u0634\u0646 \u0628\u06cc\u0627\u0646\u0627\u062a/\u062c\u0648\u0627\u0646\u0628 \u0627\u0645\u0627\u0645 \u062e\u0627\u0645\u0646\u0647\u200c\u0627\u06cc (50 \u0633\u0627\u0644 \u062c\u0644\u0627\u0644\u06cc) \u2014 RAG drag, Qwen3-Embedding-0.6B 1024d",
   "provider_type":"dedicated","base_url":"http://127.0.0.1:8116","api_endpoint":"/v1",
   "api_contract_version":"v1","healthcheck_endpoint":"/health",
   "auth_ref":"env:KHAMENEI_SPEECHES_PROVIDER_TOKEN","embedding_model":"Qwen3-Embedding-0.6B",
   "priority":6,"enabled":True,"allowed_consumers":["radio","portal","gateway","pcm23-verify"],"top_k":5},
  {"rag_id":"khamenei-books","display_name":"\u06a9\u062a\u0628 \u0627\u0645\u0627\u0645 \u062e\u0627\u0645\u0646\u0647\u200c\u0627\u06cc (qwen3-embed-06b-1024)",
   "description":"\u06a9\u062a\u0627\u0628\u200c\u0647\u0627\u06cc \u0627\u0645\u0627\u0645 \u062e\u0627\u0645\u0646\u0647\u200c\u0627\u06cc (13 \u062c\u0644\u062f ghaemiyeh) \u2014 RAG drag, Qwen3-Embedding-0.6B 1024d",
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
    d=json.load(r); print("portal allowed_rag_ids ->",d["consumer"]["allowed_rag_ids"])
PYEOF

echo "=== verify registry (khamenei* providers) ==="
curl -s -H "Authorization: Bearer $REGTOK" http://127.0.0.1:8200/api/rag-registry | python3 -c '
import json,sys
d=json.load(sys.stdin)
for p in d.get("providers",[]):
    if "khamenei" in p.get("rag_id",""):
        print("provider:",p.get("rag_id"),"|",p.get("base_url"),"| enabled:",p.get("enabled"))
'
echo "=== REGISTRY-DONE-OK ==="
