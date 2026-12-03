#!/bin/bash
# PCM-SPLIT STEP 1: backup before splitting khamenei merged collection
set -euo pipefail
TS=$(date +%Y%m%d-%H%M%S)
echo "TS=$TS"
mkdir -p /home/saber/backups/
cp /home/saber/dedicated-rag/data/khamenei/drag.db /home/saber/backups/khamenei-dragdb-$TS.db
echo "integrity khamenei: $(sqlite3 /home/saber/backups/khamenei-dragdb-$TS.db 'PRAGMA integrity_check;')"
sqlite3 /home/saber/saberprojects/persian-corpus-toolkit/backend/thesaurus.db ".backup /home/saber/backups/pct-thesaurus-$TS.db"
echo "integrity pct: $(sqlite3 /home/saber/backups/pct-thesaurus-$TS.db 'PRAGMA integrity_check;')"
sqlite3 /home/saber/dedicated-rag-registry/data/registry/rag-registry.db ".backup /home/saber/backups/rag-registry-$TS.db"
echo "integrity registry: $(sqlite3 /home/saber/backups/rag-registry-$TS.db 'PRAGMA integrity_check;')"
cd /home/saber/dedicated-rag
tar -czf /home/saber/backups/dedicated-rag-compose-$TS.tar.gz $(ls *.yml) env/ shim/
cp /www/server/panel/vhost/nginx/ragkham-bridge.conf /home/saber/backups/ragkham-bridge-$TS.conf
ls -la /home/saber/backups/khamenei-dragdb-$TS.db /home/saber/backups/pct-thesaurus-$TS.db /home/saber/backups/rag-registry-$TS.db /home/saber/backups/dedicated-rag-compose-$TS.tar.gz /home/saber/backups/ragkham-bridge-$TS.conf
echo $TS > /tmp/split-ts.txt
echo BACKUP-DONE
