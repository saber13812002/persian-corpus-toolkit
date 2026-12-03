#!/usr/bin/env bash
# jump53: clean public URL checks (no interleaving).
echo "=== corpus.ai.ismc.ir (public) ==="
curl -sk -m 20 -o /dev/null -w "http_code=%{http_code} time=%{time_total}\n" https://corpus.ai.ismc.ir/
echo "=== rag.ai.ismc.ir /api/corpora (public) ==="
curl -sk -m 20 https://rag.ai.ismc.ir/api/corpora -o /tmp/pub_corpora.json
python3 -c "import json;d=json.load(open('/tmp/pub_corpora.json'));i=d if isinstance(d,list) else (d.get('corpora') or d.get('items') or []);print('TOTAL',len(i));print('khamenei*:',[(c.get('id'),c.get('model')) for c in i if str(c.get('id','')).startswith('khamenei')])"
echo "=== rag.ai.ismc.ir frontend (public) ==="
curl -sk -m 20 -o /dev/null -w "http_code=%{http_code} time=%{time_total}\n" https://rag.ai.ismc.ir/
