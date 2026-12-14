import json
def run(args, kit):
    f = args.get('file') or 'customers'
    if f not in ('customers', 'wanted'):
        return {'error': 'file must be customers or wanted'}
    q = args.get('q') or []
    if isinstance(q, str):
        q = [q]
    n = max(1, min(60, int(args.get('n') or 15)))
    rows = []
    bad = 0
    try:
        with open('logs/' + f + '.jsonl', encoding='utf-8') as fh:
            for l in fh:
                try:
                    d = json.loads(l)
                except ValueError:
                    bad += 1
                    continue
                s = json.dumps(d, ensure_ascii=False)
                if q and not any(x in s for x in q):
                    continue
                rows.append({k: (v[:260] if isinstance(v, str) else v) for k, v in d.items()})
    except OSError as e:
        return {'error': str(e), 'rows': []}
    return {'matched': len(rows), 'bad_lines': bad, 'rows': rows[-n:]}
