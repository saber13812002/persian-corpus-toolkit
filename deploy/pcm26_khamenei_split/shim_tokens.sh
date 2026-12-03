#!/usr/bin/env bash
# READ-ONLY: s52 shim SHIM_SERVICE_TOKEN (values masked to first 12 chars for safety).
set -uo pipefail
for c in rag-khamenei-speeches-shim rag-khamenei-books-shim; do
  echo "[$c]"
  docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null \
    | grep -iE 'SHIM_SERVICE_TOKEN|SHIM_PORT|ASK_URL' \
    | sed -E 's/(SHIM_SERVICE_TOKEN=)(.{12}).*/\1\2…(masked)/'
done
