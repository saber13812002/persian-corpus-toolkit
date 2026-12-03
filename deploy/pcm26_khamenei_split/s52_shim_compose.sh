#!/usr/bin/env bash
# s52: show the LIVE shim compose files + their env_file contents (secrets masked).
for f in /home/saber/dedicated-rag/compose.khamenei-speeches-shim.yml \
         /home/saber/dedicated-rag/compose.khamenei-books-shim.yml; do
  echo "================ $f ================"
  cat "$f"
  echo
  echo "--- env_file(s) referenced (masked) ---"
  # extract env_file values, resolve relative to /home/saber/dedicated-rag, mask token lines
  grep -A2 'env_file:' "$f" | grep -oE '^\s*-\s*\S+|^\s+\S+\.(env|sh)' | tr -d ' \t-' | while read -r ef; do
    [ -z "$ef" ] && continue
    ef=$(echo "$ef" | tr -d ' ')
    case "$ef" in
      /*) full="$ef";;
      *) full="/home/saber/dedicated-rag/$ef";;
    esac
    if [ -f "$full" ]; then
      echo "## $full"
      grep -nE '=' "$full" 2>/dev/null | sed -E 's/((SHIM_SERVICE_TOKEN|RAGTOK[A-Z_]*|.*TOKEN.*)[=:].{0,6}).*/\1.../'
    else
      echo "## $full  (NOT FOUND)"
    fi
  done
  echo
done
