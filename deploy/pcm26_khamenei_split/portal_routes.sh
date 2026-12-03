#!/usr/bin/env bash
# jump53: reveal the REAL portal API routes (especially the ask/qa stream endpoint)
# and the exact request contract. Read-only.
P=/home/saber/saberprojects/rag-portal
echo "=== all @app.post / @app.get routes ==="
grep -nE '@app\.(post|get|route)' "$P/server/app.py"
echo
echo "=== call_rag_stream signature + body (around def) ==="
grep -nE 'def call_rag_stream|def call_rag\b|async def .*stream|/api/v1/qa|json=|\.post\(' "$P/server/app.py" | head -40
echo
echo "=== the ask/qa endpoint handler (show 60 lines after first match of qa) ==="
LINE=$(grep -nE '@app\.(post|get)\(.*qa' "$P/server/app.py" | head -1 | cut -d: -f1)
if [ -n "$LINE" ]; then
  echo "endpoint decorator at line $LINE:"
  sed -n "${LINE},$((LINE+70))p" "$P/server/app.py"
else
  echo "(no qa route found by that pattern; dumping all route handlers' first lines)"
  grep -nE 'def |@app\.' "$P/server/app.py" | head -60
fi
