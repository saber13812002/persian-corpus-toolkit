#!/usr/bin/env bash
# jump53: show the real /api/ask handler (3319) + how it builds the response/stream.
P=/home/saber/saberprojects/rag-portal
echo "=== /api/ask handler (3319-3440) ==="
sed -n '3319,3440p' "$P/server/app.py"
echo
echo "=== call_rag_stream body (1170-1260) ==="
sed -n '1170,1260p' "$P/server/app.py"
