"""Page the full public ledger once into a local snapshot (read-only, no auth)."""
import json, sys, time, urllib.request
out, after, rows = sys.argv[1], 0, []
while True:
    with urllib.request.urlopen(f'https://market.ourolabs.ai/api/ledger?after={after}&limit=500', timeout=60) as r:
        page = json.loads(r.read())
    if not page: break
    rows += page; after = page[-1]['seq']
    if len(page) < 2: break
with open(out, 'w', encoding='utf-8') as f:
    for e in rows: f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + '\n')
print(json.dumps({'fetched_at': time.time(), 'count': len(rows), 'head_seq': rows[-1]['seq'], 'head_hash': rows[-1]['hash']}))
