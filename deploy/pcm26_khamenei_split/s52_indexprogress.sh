#!/usr/bin/env bash
# READ-ONLY: confirm speeches index is advancing (not stalled).
set -uo pipefail
echo "=== speeches index.log head+tail ==="
docker exec khamenei-speeches-rag sh -lc 'head -3 /data/index.log; echo ...; tail -8 /data/index.log' 2>&1
echo
echo "=== stats delta (two samples, 15s apart) ==="
get_stats() {
  local T
  T="$(docker inspect khamenei-speeches-rag --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | grep -iE 'RAG_SERVICE_TOKEN|SERVICE_TOKEN' | head -1 | cut -d= -f2-)"
  curl -s -m 10 -H "Authorization: Bearer $T" http://127.0.0.1:8116/v1/stats 2>/dev/null | python3 -c 'import sys,json;d=json.load(sys.stdin);print("embedded %s / %s  (%.1f%%)"%(d["embedded"],d["chunks"],100.0*d["embedded"]/max(1,d["chunks"])))'
}
echo "t0 : $(get_stats)"
sleep 15
echo "t1 : $(get_stats)"
