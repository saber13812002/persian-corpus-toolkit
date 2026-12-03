#!/usr/bin/env bash
# READ-ONLY: portal call_rag_stream auth (host llm) + shim SHIM_SERVICE_TOKEN (host s52).
set -uo pipefail
R=/home/saber/saberprojects/rag-portal/server/app.py
echo "=== portal call_rag_stream (lines 1168-1230) ==="
sed -n '1168,1230p' "$R"
echo
echo "=== grep Authorization / Bearer in call_rag_stream region ==="
sed -n '1168,1240p' "$R" | grep -nE 'Authorization|Bearer|token|headers|url|path' | head -30
