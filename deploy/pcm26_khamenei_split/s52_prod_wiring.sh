#!/usr/bin/env bash
# s52: reveal the REAL production wiring for the khamenei split (no secrets printed).
echo "=== all khamenei/tasnim containers ==="
docker ps --format '{{.Names}}\t{{.Image}}\t{{.Ports}}\t{{.Status}}' | grep -iE 'khamenei|tasnim|rag' || echo "(none)"

echo
echo "=== shim compose labels (project dir) ==="
for c in rag-khamenei-speeches-shim rag-khamenei-books-shim rag-khamenei-speeches-rag rag-khamenei-books-rag; do
  echo "-- $c --"
  docker inspect "$c" --format 'workdir={{index .Config.Labels "com.docker.compose.project.working_dir"}} proj={{index .Config.Labels "com.docker.compose.project"}} service={{index .Config.Labels "com.docker.compose.service"}}' 2>/dev/null || echo "(container not found)"
done

echo
echo "=== nginx bridge vhost (locations only, no secrets) ==="
for f in /www/server/panel/vhost/nginx/ragkham-bridge.conf /www/server/panel/vhost/nginx/*ragkham* ; do
  [ -f "$f" ] && { echo "-- $f --"; grep -nE 'server_name|listen|location|proxy_pass' "$f"; }
done

echo
echo "=== where is SHIM_SERVICE_TOKEN set? search shim compose/env (masked) ==="
find /home/saber -maxdepth 4 -iname '*.yml' -o -iname '*.yaml' -o -iname '.env' 2>/dev/null | grep -iE 'shim|khamenei|tasnim|rag' | while read -r f; do
  echo "-- $f --"
  grep -nE 'SHIM_SERVICE_TOKEN|SHIM_PORT|KHAMENEI_ASK_URL|env_file|image:' "$f" 2>/dev/null | sed -E 's/(SHIM_SERVICE_TOKEN[=: ]*.{6}).*/\1.../' 
done
