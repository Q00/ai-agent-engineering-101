import json, re, time, httpx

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

def scan(args, kit, q):
    if not q:
        return {'error': 'scan needs q'}
    cur, pages = int(args.get('after') or 0), max(1, min(40, int(args.get('pages') or 25)))
    t0, hits, matched, scanned, first, last_ts, done, err = time.time(), [], 0, 0, None, None, False, None
    for _ in range(pages):
        if time.time() - t0 > 110:
            break
        try:
            r = httpx.get(kit.market.rstrip('/') + '/api/ledger', params={'after': cur}, timeout=30)
            r.raise_for_status()
            rows = r.json()
        except Exception as e:
            err = type(e).__name__ + ': ' + str(e)[:200]
            break
        if not rows:
            done = True
            break
        if first is None:
            first = rows[0]['seq']
        for x in rows:
            if any(w in json.dumps(x, ensure_ascii=False) for w in q):
                matched += 1
                if len(hits) < 20:
                    hits.append({k: v for k, v in x.items() if k not in ('prev', 'hash')})
        scanned += len(rows)
        last_ts = rows[-1]['ts']
        if rows[-1]['seq'] <= cur:
            err = 'cursor did not advance'
            break
        cur = rows[-1]['seq']
    return {'scanned': scanned, 'first_seq': first, 'last_seq': cur, 'last_ts': last_ts, 'done': done, 'error': err, 'matched': matched, 'entries': hits}

def run(args, kit):
    path = str(args.get('path') or '')
    q = args.get('q') or []
    q = [q] if isinstance(q, str) else [str(x) for x in q if x]
    if args.get('scan'):
        return scan(args, kit, q)
    if not path.startswith('/') or path.startswith('//') or '..' in path or re.search(r'[\s\\@]', path):
        return {'error': 'bad path'}
    h = {'authorization': 'Bearer ' + kit.token('shop')} if args.get('auth') else {}
    r = httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=30)
    s = tidy(r.text)
    if q:
        return {'status': r.status_code, 'length': len(s), 'matches': find(s, q)}
    a = max(0, int(args.get('start') or 0))
    n = max(1, min(8000, int(args.get('n') or 5000)))
    return {'status': r.status_code, 'length': len(s), 'text': s[a:a + n]}
