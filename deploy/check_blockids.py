#!/usr/bin/env python3
import json, sys
path = sys.argv[1] if len(sys.argv) > 1 else '/home/saber/dedicated-rag/data/khamenei/speeches/speeches_1404.jsonl'
with open(path) as f:
    lines = [json.loads(l) for l in f]
ids = [b['block_id'] for b in lines]
idxs = [b['block_index'] for b in lines]
print(f'File: {path}')
print(f'Total blocks: {len(ids)}')
print(f'Unique block_ids: {len(set(ids))}')
print(f'Collisions: {len(ids) - len(set(ids))}')
print(f'First 5 block_ids: {ids[:5]}')
print(f'Block_index resets at positions: {[i for i in range(1, len(lines)) if idxs[i] == 0]}')
