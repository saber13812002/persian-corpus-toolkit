#!/usr/bin/env bash
# s52 READ-ONLY: cross-contamination + collection inventory for the split.
D=/home/saber/dedicated-rag
echo "=== data dirs ==="
ls -la "$D/data/" 2>/dev/null | grep -iE 'khamenei'

echo
echo "=== speeches instance (expect 0 book_%, N speeches_%) ==="
sqlite3 "file:$D/data/khamenei-speeches/drag.db?mode=ro" \
  "SELECT 'total_chunks', COUNT(*) FROM chunks;
   SELECT 'book_%', COUNT(*) FROM chunks WHERE source_file LIKE 'book_%';
   SELECT 'speeches_%', COUNT(*) FROM chunks WHERE source_file LIKE 'speeches_%';
   SELECT 'distinct_source_files', COUNT(DISTINCT source_file) FROM chunks;" 2>&1

echo
echo "=== books instance (expect 0 speeches_%, N book_%) ==="
sqlite3 "file:$D/data/khamenei-books/drag.db?mode=ro" \
  "SELECT 'total_chunks', COUNT(*) FROM chunks;
   SELECT 'book_%', COUNT(*) FROM chunks WHERE source_file LIKE 'book_%';
   SELECT 'speeches_%', COUNT(*) FROM chunks WHERE source_file LIKE 'speeches_%';
   SELECT 'distinct_source_files', COUNT(DISTINCT source_file) FROM chunks;" 2>&1

echo
echo "=== sample source_file values (speeches) ==="
sqlite3 "file:$D/data/khamenei-speeches/drag.db?mode=ro" "SELECT DISTINCT source_file FROM chunks ORDER BY source_file LIMIT 8;" 2>&1
echo "=== sample source_file values (books) ==="
sqlite3 "file:$D/data/khamenei-books/drag.db?mode=ro" "SELECT DISTINCT source_file FROM chunks ORDER BY source_file LIMIT 8;" 2>&1
