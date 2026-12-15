import json, os

def run(args, kit):
    f = str(args.get('file') or 'state/offers.jsonl')
    if not f.startswith('state/') or '..' in f:
        return {'error': 'only state/ files'}
    q = args.get('q') or []
    if isinstance(q, str):
        q = [q]
    n = int(args.get('n') or 20)
    tail = int(args.get('tail') or 5000)
    if not os.path.exists(f):
        return {'error': 'missing', 'file': f}
    out = []
    if f.endswith('.jsonl'):
        with open(f, encoding='utf-8', errors='replace') as fh:
            lines = fh.readlines()[-tail:]
        for ln in lines:
            if not q or any(s in ln for s in q):
                out.append(ln.strip()[:400])
        return {'file': f, 'total': len(lines), 'matches': len(out), 'rows': out[-n:]}
    try:
        d = json.load(open(f, encoding='utf-8'))
    except Exception as e:
        return {'error': str(e)[:200]}
    items = d.items() if isinstance(d, dict) else enumerate(d)
    for k, v in items:
        s = json.dumps({str(k): v}, ensure_ascii=False)
        if not q or any(x in s for x in q):
            out.append(s[:400])
    return {'file': f, 'matches': len(out), 'rows': out[:n]}
