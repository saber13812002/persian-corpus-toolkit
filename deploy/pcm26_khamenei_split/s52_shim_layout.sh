#!/usr/bin/env bash
# s52: inspect how the khamenei shims store SHIM_SERVICE_TOKEN + how they're run.
echo "=== shim container env (masked) + image + how started ==="
for c in rag-khamenei-speeches-shim rag-khamenei-books-shim; do
  echo "== $c =="
  docker inspect "$c" --format 'image={{.Config.Image}} restart={{.HostConfig.RestartPolicy.Name}}' 2>/dev/null
  # show the env var name/value length without printing the secret
  docker exec "$c" sh -c 'v=$SHIM_SERVICE_TOKEN; echo "SHIM_SERVICE_TOKEN len=${#v} head=${v:0:6}"; echo "SHIM_PORT=$SHIM_PORT"; echo "KHAMENEI_ASK_URL=$KHAMENEI_ASK_URL"' 2>/dev/null
done

echo
echo "=== look for compose project dir for the shims ==="
for c in rag-khamenei-speeches-shim rag-khamenei-books-shim; do
  echo "-- $c compose labels --"
  docker inspect "$c" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}} | proj={{index .Config.Labels "com.docker.compose.project"}}' 2>/dev/null
done

echo
echo "=== candidate shim compose/env files under /home/saber ==="
find /home/saber -maxdepth 3 \( -iname '*shim*' -o -iname '*.env' \) 2>/dev/null | grep -iE 'shim|khamenei|tasnim' | head -50
