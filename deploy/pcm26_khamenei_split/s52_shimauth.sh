#!/usr/bin/env bash
# READ-ONLY: shim source (auth contract) + instance service-token env names.
set -uo pipefail
echo "=== locate shim source on s52 ==="
grep -rls 'rag-khamenei-shim\|qa/stream\|KHAMENEI_ASK_URL' /home/saber 2>/dev/null | grep -vE 'node_modules|\.venv|site-packages' | head
echo
echo "=== shim source (full, if small) ==="
F=$(grep -rls 'KHAMENEI_ASK_URL' /home/saber 2>/dev/null | grep -vE 'node_modules|\.venv|site-packages' | grep -iE 'shim|kham' | head -1)
echo "file: ${F:-NOT FOUND}"
[ -n "$F" ] && sed -n '1,200p' "$F"
echo
echo "=== instance env var NAMES that look like service token (values masked) ==="
for c in khamenei-speeches-rag khamenei-books-rag; do
  echo "[$c]"
  docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | grep -iE 'token|secret|auth' | sed -E 's/=(.{8}).*/=\8…/'
done
