#!/bin/bash
# PCM-26: Split merged khamenei collection into speeches + books.
# Creates 2 new drag instances (8116 speeches, 8117 books), 2 shims (8133/8134),
# ingests + indexes each, registers in rag-registry, adds nginx routes.
# Run on s52 as saber. Idempotent: skips steps already done.
set -euo pipefail
D=/home/saber/dedicated-rag
RD=/home/saber/dedicated-rag-registry
SVC=$D/split  # staging dir (scp'd files)
fail(){ echo "!!! FAILED at [$1]: $2" >&2; exit 1; }
STEP=init

# 0. preconditions
[ -f "$SVC/compose.khamenei-speeches.yml" ] || fail pre "staging files missing in $SVC"
[ -f "$SVC/compose.khamenei-books.yml" ] || fail pre "staging files missing"
[ -f "$SVC/khamenei-books-manifest.json" ] || fail pre "books manifest missing"
[ -f "$SVC/nginx_additions.conf" ] || fail pre "nginx additions missing"
[ -f /tmp/pcm23-regtok ] || fail pre "/tmp/pcm23-regtok missing"
REGTOK=$(cat /tmp/pcm23-regtok)

echo "=== 1. data dirs + manifests + env ==="
mkdir -p "$D/data/khamenei-speeches" "$D/data/khamenei-books"
cp "$SVC/khamenei-books-manifest.json" "$D/data/khamenei-books/books_manifest.json"
cp "$D/data/khamenei/speeches_manifest.json" "$D/data/khamenei-speeches/speeches_manifest.json"
# speeches: fix collection_id in the copied manifest (point at new collection)
python3 -c "
import json
p='$D/data/khamenei-speeches/speeches_manifest.json'
m=json.load(open(p))
m['collection']['collection_id']='c-khamenei-speeches'
m['collection']['source_id']='khamenei-speeches'
m['collection']['name']='بیانات امام خامنه‌ای'
json.dump(m,open(p,'w'),ensure_ascii=False,indent=1)
print('speeches manifest collection_id ->',m['collection']['collection_id'])
"
# env files (fresh tokens, never echoed)
if [ ! -f "$D/env/khamenei-speeches.env" ]; then
  T=$(openssl rand -hex 24)
  sed -e "s/^DRAG_SOURCE_ID=.*/DRAG_SOURCE_ID=khamenei-speeches/" \
      -e "s/^DRAG_SERVICE_TOKEN=.*/DRAG_SERVICE_TOKEN=${T}/" \
      "$D/env/khamenei.env" > "$D/env/khamenei-speeches.env"
  chmod 600 "$D/env/khamenei-speeches.env"; echo "speeches env created"
fi
if [ ! -f "$D/env/khamenei-books.env" ]; then
  T=$(openssl rand -hex 24)
  sed -e "s/^DRAG_SOURCE_ID=.*/DRAG_SOURCE_ID=khamenei-books/" \
      -e "s/^DRAG_SERVICE_TOKEN=.*/DRAG_SERVICE_TOKEN=${T}/" \
      "$D/env/khamenei.env" > "$D/env/khamenei-books.env"
  chmod 600 "$D/env/khamenei-books.env"; echo "books env created"
fi

echo "=== 2. copy compose files ==="
cp "$SVC/compose.khamenei-speeches.yml" "$D/compose.khamenei-speeches.yml"
cp "$SVC/compose.khamenei-books.yml" "$D/compose.khamenei-books.yml"
cp "$SVC/compose.khamenei-speeches-shim.yml" "$D/compose.khamenei-speeches-shim.yml"
cp "$SVC/compose.khamenei-books-shim.yml" "$D/compose.khamenei-books-shim.yml"

echo "=== 3. up -d both drag instances ==="
cd "$D"
docker compose -f compose.khamenei-speeches.yml up -d
docker compose -f compose.khamenei-books.yml up -d
ok=""
for i in $(seq 1 45); do
  a=$(curl -sf -o /dev/null -w '%{http_code}' http://127.0.0.1:8116/health || true)
  b=$(curl -sf -o /dev/null -w '%{http_code}' http://127.0.0.1:8117/health || true)
  if [ "$a" = 200 ] && [ "$b" = 200 ]; then ok=yes; break; fi
  sleep 2
done
[ "$ok" = yes ] || fail health "drag instances not healthy after 90s (8116=$a 8117=$b)"
echo "both drag instances healthy"
curl -s http://127.0.0.1:8116/health | head -c 300; echo
curl -s http://127.0.0.1:8117/health | head -c 300; echo

echo "=== 4. ingest manifests ==="
docker exec khamenei-speeches-rag python -m drag.cli ingest-manifest --manifest /data/speeches_manifest.json 2>&1 | tail -3
docker exec khamenei-books-rag python -m drag.cli ingest-manifest --manifest /data/books_manifest.json 2>&1 | tail -3

echo "=== 5. start index (background, resume-safe) ==="
if docker exec khamenei-speeches-rag sh -c 'for p in /proc/[0-9]*; do c=$(tr "\0" " " < "$p/cmdline" 2>/dev/null); case "$c" in "python -m drag.cli index"*) echo ALIVE; exit 0;; esac; done; exit 1' 2>/dev/null | grep -q ALIVE; then
  echo "speeches index already alive"
else
  nohup docker exec khamenei-speeches-rag python -m drag.cli index --collection-id c-khamenei-speeches >> "$D/data/khamenei-speeches/index.log" 2>&1 &
  echo "speeches index started (pid $!), log: $D/data/khamenei-speeches/index.log"
fi
if docker exec khamenei-books-rag sh -c 'for p in /proc/[0-9]*; do c=$(tr "\0" " " < "$p/cmdline" 2>/dev/null); case "$c" in "python -m drag.cli index"*) echo ALIVE; exit 0;; esac; done; exit 1' 2>/dev/null | grep -q ALIVE; then
  echo "books index already alive"
else
  nohup docker exec khamenei-books-rag python -m drag.cli index --collection-id c-khamenei-books >> "$D/data/khamenei-books/index.log" 2>&1 &
  echo "books index started (pid $!), log: $D/data/khamenei-books/index.log"
fi
echo "=== INDEXING IN BACKGROUND ==="
echo "Check progress: tail $D/data/khamenei-speeches/index.log $D/data/khamenei-books/index.log"
echo "When both show remaining=0, run: bash $SVC/split_index_done.sh"
echo "SETUP-OK (indexing in background)"
