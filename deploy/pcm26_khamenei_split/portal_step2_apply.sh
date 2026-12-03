#!/usr/bin/env bash
# STEP 2 (portal host llm): apply app.py + .env + compose edits (backup first).
# Idempotent. Persian names built from unicode escapes (no raw UTF-8 in this file).
set -euo pipefail
P=/home/saber/saberprojects/rag-portal
cd "$P"
TS=$(date +%Y%m%d-%H%M%S)

echo "=== pre-edit backups ==="
cp -v server/app.py "server/app.py.bak-split-$TS"
cp -v .env ".env.bak-split-$TS"
cp -v docker-compose.yml "docker-compose.yml.bak-split-$TS"

echo
echo "=== PATCH 1: server/app.py (add two models) ==="
python3 - <<'PY'
p = "/home/saber/saberprojects/rag-portal/server/app.py"
s = open(p, encoding="utf-8").read()

alias_line = '    "rag-khamenei": "RAGTOK_KHAMENEI",\n'
add_aliases = ('    "rag-khamenei-speeches": "RAGTOK_KHAMENEI_SPEECHES",\n'
               '    "rag-khamenei-books": "RAGTOK_KHAMENEI_BOOKS",\n')
if '"rag-khamenei-speeches"' not in s:
    assert s.count(alias_line) == 1, "alias anchor count != 1"
    s = s.replace(alias_line, alias_line + add_aliases, 1)
    print("patched _RAGTOK_ALIASES: +2 entries")
else:
    print("_RAGTOK_ALIASES already present")

tok_anchor = '"rag-tasnim", "rag-khamenei", "rag-mizan", "rag-manla", "rag-alghadir",'
add_tok = '"rag-khamenei-speeches", "rag-khamenei-books", "rag-mizan", "rag-manla", "rag-alghadir",'
if '"rag-khamenei-speeches"' in s:
    print("RAG_SERVICE_TOKENS tuple already present")
else:
    assert s.count(tok_anchor) == 1, "token tuple anchor count != 1"
    s = s.replace(tok_anchor, add_tok, 1)
    print("patched RAG_SERVICE_TOKENS tuple: +2 entries")

open(p, "w", encoding="utf-8").write(s)
print("app.py written")
PY
echo "--- verify app.py patched (grep) ---"
grep -nE 'rag-khamenei-speeches|rag-khamenei-books' server/app.py
echo
echo "=== python syntax check ==="
python3 -c "import ast; ast.parse(open('server/app.py',encoding='utf-8').read()); print('AST OK')"

echo
echo "=== PATCH 2: .env (RAG_BASE_URLS + 2 tokens, idempotent) ==="
python3 - <<'PY'
import json, re
p = "/home/saber/saberprojects/rag-portal/.env"
lines = open(p, encoding="utf-8").read().splitlines()
out = []
urls = {"rag-khamenei-speeches": "http://172.30.0.133/ragkham-speeches",
        "rag-khamenei-books": "http://172.30.0.133/ragkham-books"}
tok = {"RAGTOK_KHAMENEI_SPEECHES": "51af272cf4ad",
       "RAGTOK_KHAMENEI_BOOKS": "ed36af543f4a"}
have_tok = {k for k in tok if any(l.startswith(k + "=") for l in lines)}
have_urls = set()
new_lines = []
for l in lines:
    if l.startswith("RAG_BASE_URLS="):
        d = json.loads(l.split("=", 1)[1])
        added = []
        for k, v in urls.items():
            if k not in d:
                d[k] = v; added.append(k)
        l = "RAG_BASE_URLS=" + json.dumps(d, ensure_ascii=False)
        have_urls = set(urls)
        new_lines.append(l)
        print("RAG_BASE_URLS updated, added:", added or "none")
    else:
        new_lines.append(l)
if len(new_lines) < len(lines) or True:
    pass
# append missing tokens after the RAGTOK_KHAMENEI line (keep them together)
if len(have_tok) < 2:
    insert_at = None
    for i, l in enumerate(new_lines):
        if l.startswith("RAGTOK_KHAMENEI="):
            insert_at = i + 1; break
    to_add = [f"{k}={v}" for k, v in tok.items() if k not in have_tok]
    if insert_at is None:
        new_lines += to_add
    else:
        new_lines[insert_at:insert_at] = to_add
    print("token lines added:", to_add)
else:
    print("token lines already present")
open(p, "w", encoding="utf-8").write("\n".join(new_lines) + "\n")
print(".env written")
PY
echo "--- verify .env (RAG_BASE_URLS + new token lines, values masked) ---"
grep -nE 'RAG_BASE_URLS=' .env
grep -nE '^RAGTOK_KHAMENEI(_SPEECHES|_BOOKS)=' .env | sed -E 's/=(.{8}).*/=\1…/'
grep -nE '^RAGTOK_KHAMENEI=' .env | sed -E 's/=(.{8}).*/=\1…/'

echo
echo "=== PATCH 3: docker-compose.yml (env passthrough, idempotent) ==="
python3 - <<'PY'
p = "/home/saber/saberprojects/rag-portal/docker-compose.yml"
s = open(p, encoding="utf-8").read()
anchor = "      - RAGTOK_KHAMENEI=${RAGTOK_KHAMENEI:-}\n"
add = ("      - RAGTOK_KHAMENEI_SPEECHES=${RAGTOK_KHAMENEI_SPEECHES:-}\n"
       "      - RAGTOK_KHAMENEI_BOOKS=${RAGTOK_KHAMENEI_BOOKS:-}\n")
if "RAGTOK_KHAMENEI_SPEECHES" not in s:
    assert s.count(anchor) == 1, "compose anchor count != 1"
    s = s.replace(anchor, anchor + add, 1)
    print("compose patched: +2 env lines")
else:
    print("compose already patched")
open(p, "w", encoding="utf-8").write(s)
print("compose written")
PY
echo "--- verify compose (grep) ---"
grep -nE 'RAGTOK_KHAMENEI' docker-compose.yml

echo
echo "=== compose config (validate interpolation) ==="
docker compose config >/dev/null 2> /tmp/compose_cfg.err && echo "compose config OK" || { echo "compose config FAILED"; cat /tmp/compose_cfg.err; }
