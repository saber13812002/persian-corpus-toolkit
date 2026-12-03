#!/usr/bin/env bash
# READ-ONLY: shim auth contract + instance token env names (fast, scoped).
set -uo pipefail
echo "=== locate shim source (scoped, fast) ==="
F=$(find /home/saber/dedicated-rag* /home/saber/saberprojects -maxdepth 3 -type f \( -name '*shim*.py' -o -name 'rag-khamenei-shim.py' \) 2>/dev/null | head -3)
echo "candidates:"; echo "$F"
# fallback: search only likely dirs
if [ -z "$F" ]; then
  F=$(grep -rls 'KHAMENEI_ASK_URL' /home/saber/dedicated-rag* /home/saber/saberprojects 2>/dev/null | grep -vE 'node_modules|\.venv|site-packages' | head -3)
  echo "fallback candidates:"; echo "$F"
fi
SHIM=$(echo "$F" | head -1)
echo
echo "=== shim source: $SHIM (auth-related lines) ==="
[ -n "$SHIM" ] && grep -nE 'Bearer|Authorization|token|do_POST|do_GET|qa/stream|KHAMENEI_ASK_URL|headers|self.headers' "$SHIM"
echo
echo "=== FULL shim source (if <=220 lines) ==="
if [ -n "$SHIM" ]; then
  LINES=$(wc -l < "$SHIM")
  echo "line count: $LINES"
  if [ "$LINES" -le 220 ]; then sed -n '1,220p' "$SHIM"; else echo "(too long, showing head 120)"; sed -n '1,120p' "$SHIM"; fi
fi
echo
echo "=== instance env var NAMES that look like service token (values masked) ==="
for c in khamenei-speeches-rag khamenei-books-rag; do
  echo "[$c]"
  docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | grep -iE 'token|secret|auth' | sed -E 's/=(.{8}).*/=\8…/'
done
