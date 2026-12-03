#!/usr/bin/env bash
# s52 READ-ONLY: confirm the chat-LLM outage (not a split fault) + citation detail.
echo "=== upstream chat LLM 172.22.188.80:8000 reachability ==="
curl -s -m 8 -o /dev/null -w 'http_code=%{http_code} time=%{time_total}\n' http://172.22.188.80:8000/health 2>&1 || echo "CONNECT-FAIL (unreachable)"
curl -s -m 8 http://172.22.188.80:8000/v1/models 2>&1 | head -c 300; echo

echo
echo "=== LiteLLM proxy on s52 :4000 health ==="
curl -s -m 8 -o /dev/null -w 'http_code=%{http_code}\n' http://127.0.0.1:4000/health/liveliness 2>&1 || echo "(no liveliveness)"
echo "models configured (count only):"
curl -s -m 8 http://127.0.0.1:4000/v1/models 2>&1 | python3 -c 'import sys,json;
try:
  d=json.load(sys.stdin); print(len(d.get("data",[])),"models"); [print("  ",m.get("id")) for m in d.get("data",[])][:12]
except Exception as e: print("parse-fail:",e)' 2>&1

echo
echo "=== a real chat completion attempt (1 short token) to capture the exact error ==="
curl -s -m 20 http://127.0.0.1:4000/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"qwen3.8-27b-uncensored","messages":[{"role":"user","content":"hi"}],"max_tokens":5}' 2>&1 | head -c 400; echo
