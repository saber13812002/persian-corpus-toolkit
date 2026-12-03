#!/usr/bin/env bash
# s52 READ-ONLY: current index progress for both instances + container status.
get_stats() {
  local host="$1" tok
  tok="$(docker inspect "$2" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | grep -iE 'RAG_SERVICE_TOKEN|SERVICE_TOKEN' | head -1 | cut -d= -f2-)"
  curl -s -m 10 -H "Authorization: Bearer $tok" "http://127.0.0.1:$host/v1/stats" 2>/dev/null \
   | python3 -c 'import sys,json;
try:
  d=json.load(sys.stdin); print("  embedded %s / %s (%.1f%%)"%(d.get("embedded"),d.get("chunks"),100.0*(d.get("embedded") or 0)/max(1,d.get("chunks") or 1)))
except Exception as e: print("  stats-fail:",e)'
}
echo "=== container status ==="
docker ps --format '{{.Names}}\t{{.Status}}' | grep -iE 'khamenei-(speeches|books)'
echo
echo "=== speeches :8116 (khamenei-speeches-rag) ==="
get_stats 8116 khamenei-speeches-rag
echo "=== books :8117 (khamenei-books-rag) ==="
get_stats 8117 khamenei-books-rag
echo
echo "=== speeches index.log tail ==="
docker exec khamenei-speeches-rag sh -lc 'tail -3 /data/index.log' 2>&1
