import json, os

def run(args, kit):
    n = int(args.get('n', 30))
    p = 'logs/customers.jsonl'
    if not os.path.exists(p):
        return {'total': 0, 'entries': []}
    rows = []
    with open(p, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                rows.append({'raw': line[:300]})
    return {'total': len(rows), 'entries': rows[-n:]}
