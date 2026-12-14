import json, re, httpx

def tidy(s):
    try:
        return json.dumps(json.loads(s), ensure_ascii=False)
    except ValueError:
        return s

def find(s, q):
    out, last = [], -1
    for m in re.finditer('|'.join(re.escape(x) for x in q), s):
        if m.start() < last:
            continue
        last = min(len(s), m.end() + 400)
        out.append(s[max(0, m.start() - 400):last])
        if len(out) >= 8:
            break
    return out

def run(args, kit):
    path = str(args.get('path') or '')
    if not path.startswith('/') or path.startswith('//') or '..' in path or re.search(r'[\s\\@]', path):
        return {'error': 'bad path'}
    h = {'authorization': 'Bearer ' + kit.token('shop')} if args.get('auth') else {}
    r = httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=30)
    s = tidy(r.text)
    q = args.get('q') or []
    q = [q] if isinstance(q, str) else [str(x) for x in q if x]
    if q:
        return {'status': r.status_code, 'length': len(s), 'matches': find(s, q)}
    a = max(0, int(args.get('start') or 0))
    n = max(1, min(8000, int(args.get('n') or 5000)))
    return {'status': r.status_code, 'length': len(s), 'text': s[a:a + n]}
