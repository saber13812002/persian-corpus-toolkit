#!/usr/bin/env bash
# READ-ONLY v2: correct container names + robust registry/nginx probing.
set -uo pipefail
echo "=== s52 khamenei instances (status) ==="
docker ps -a --format '{{.Names}}\t{{.Status}}\t{{.Ports}}' 2>/dev/null | grep -iE 'khamenei-(speeches|books)-rag' || echo "(none)"
echo
echo "=== speeches index progress (khamenei-speeches-rag, tail) ==="
docker logs --tail 6 khamenei-speeches-rag 2>&1 | grep -iE 'embed|index|chunk|done|error|progress|/2' | tail -6 || docker logs --tail 4 khamenei-speeches-rag 2>&1
echo
echo "=== books index status (khamenei-books-rag, tail) ==="
docker logs --tail 6 khamenei-books-rag 2>&1 | grep -iE 'embed|index|chunk|done|error|progress|/3|3538' | tail -6 || docker logs --tail 4 khamenei-books-rag 2>&1
echo
echo "=== s52 registry location + token ==="
ls -l /tmp/pcm23-regtok 2>/dev/null && echo "token present" || echo "NO /tmp/pcm23-regtok"
docker ps --format '{{.Names}}\t{{.Ports}}' 2>/dev/null | grep -iE 'registry|8200' || echo "(no registry container matched)"
echo
echo "=== s52 nginx bridge routes (locate file first) ==="
F=$(ls /etc/nginx/conf.d/ragkham-bridge.conf /etc/nginx/sites-enabled/ragkham-bridge.conf 2>/dev/null | head -1)
echo "file: ${F:-NOT FOUND}"
[ -n "$F" ] && grep -nE 'location /ragkham|proxy_pass|server_name' "$F" 2>/dev/null | head -30
echo
echo "=== direct stats probes (portable) ==="
echo "-- 8116 (speeches) /v1/stats --"
curl -s -m 8 http://127.0.0.1:8116/v1/stats 2>/dev/null | head -c 400; echo
echo "-- 8117 (books) /v1/stats --"
curl -s -m 8 http://127.0.0.1:8117/v1/stats 2>/dev/null | head -c 400; echo
echo "-- 8133 (speeches shim) /health --"
curl -s -m 8 http://127.0.0.1:8133/health 2>/dev/null | head -c 200; echo
echo "-- 8134 (books shim) /health --"
curl -s -m 8 http://127.0.0.1:8134/health 2>/dev/null | head -c 200; echo
