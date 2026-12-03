#!/usr/bin/env bash
# STEP 4c (portal host llm): can we reach s52 (172.30.0.133) directly from the portal host?
echo "=== test direct ssh jump53 -> s52 IP ==="
if ssh -o StrictHostKeyChecking=no -o BatchMode=yes -o ConnectTimeout=15 saber@172.30.0.133 'echo S52_REACHABLE_FROM_JUMP53; docker ps --format "{{.Names}}" | grep -E "khamenei-(speeches|books)-shim"'; then
  echo "rc=$? (direct reachable)"
else
  echo "rc=$? (NOT reachable directly)"
fi
