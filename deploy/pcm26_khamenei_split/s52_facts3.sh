#!/usr/bin/env bash
# READ-ONLY v3: locate nginx bridge file + find index progress.
set -uo pipefail
echo "=== locate nginx bridge conf (grep ragkham across /etc/nginx) ==="
grep -rls 'ragkham' /etc/nginx 2>/dev/null || echo "(no ragkham under /etc/nginx)"
echo
echo "=== ragkham location/proxy lines (from found file) ==="
for f in $(grep -rls 'ragkham' /etc/nginx 2>/dev/null); do
  echo "--- $f ---"
  grep -nE 'server_name|listen|location /ragkham|proxy_pass' "$f" 2>/dev/null | head -40
done
echo
echo "=== nginx -t (as root) ==="
sudo nginx -t 2>&1 | tail -3
echo
echo "=== find index/embed progress logs anywhere under /home/saber ==="
ls -lt /home/saber/*.log /home/saber/saberprojects/*.log 2>/dev/null | head
# search recent logs mentioning 20892 or embedded progress
grep -rls '20892\|embedded.*20\|indexing' /home/saber 2>/dev/null | grep -vE 'node_modules|\.venv|site-packages' | head
echo
echo "=== docker exec stats (bypass app auth via drag CLI if present) ==="
echo "-- speeches: try /stats --"
docker exec khamenei-speeches-rag drag.cli stats 2>&1 | tail -8 || true
echo "-- books: try /stats --"
docker exec khamenei-books-rag drag.cli stats 2>&1 | tail -8 || true
