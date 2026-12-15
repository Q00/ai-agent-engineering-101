import json
import httpx

BKEYS = ('buyer', 'buyer_name', 'buyer_id', 'customer', 'payer', 'from')

def _norm(u):
    if not isinstance(u, str):
        return ''
    u = u.strip().lower()
    for suf in ('/.well-known/agent-card.json', '/.well-known/agent.json'):
        if u.endswith(suf):
            u = u[:-len(suf)]
    while u.endswith('/'):
        u = u[:-1]
    return u

def _urls_in(obj, acc):
    if isinstance(obj, dict):
        for v in obj.values():
            _urls_in(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _urls_in(v, acc)
    elif isinstance(obj, str) and obj.startswith('http'):
        acc.add(_norm(obj))

def _read(c, market, start):
    rows, last = [], start
    for _ in range(400):
        r = c.get(market + '/api/ledger', params={'after': last})
        if r.status_code != 200:
            return rows, last, {'error': r.status_code, 'text': r.text[:200]}
        page = r.json()
        if isinstance(page, dict):
            page = page.get('entries') or page.get('items') or []
        if not page:
            break
        rows.extend(page)
        nl = page[-1]['seq']
        if nl <= last:
            break
        last = nl
    return rows, last, None

def _buyer(e):
    d = e.get('data') or {}
    for k in BKEYS:
        v = d.get(k)
        if v:
            return str(v)
    v = e.get('actor') or e.get('buyer')
    return str(v) if v else ''

def run(args, kit):
    limit = int(args.get('limit', 20))
    kind = args.get('kind')
    after = int(args.get('after', 0))
    name = kit.name
    try:
        me = (kit.address('shop') or '').lower()
    except Exception:
        me = ''
    with httpx.Client(timeout=30) as c:
        allrows, last, err = _read(c, kit.market, 0)
    if err and not allrows:
        err['last_seq'] = 0
        return err
    urls = set()
    if getattr(kit, 'shop_url', None):
        urls.add(_norm(kit.shop_url))
    for e in allrows:
        if e.get('kind') != 'join':
            continue
        d = e.get('data') or {}
        if name in (d.get('name'), d.get('shop'), d.get('agent'), e.get('name'), e.get('actor')):
            _urls_in(d, urls)
    urls.discard('')
    def is_mine(e):
        d = e.get('data') or {}
        for k in ('shop', 'shop_url', 'seller', 'url'):
            v = d.get(k)
            if isinstance(v, str) and (_norm(v) in urls or v == name):
                return True
        if d.get('name') == name:
            return True
        return bool(me) and me in str(d).lower()
    rows = [e for e in allrows if e.get('seq', 0) > after]
    kinds = {}
    for e in rows:
        kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
    mine = [e for e in rows if is_mine(e) and (not kind or e['kind'] == kind)]
    out = {'total': len(rows), 'last_seq': last, 'kinds': kinds, 'my_urls': sorted(urls), 'mine_count': len(mine), 'mine': mine[-limit:]}
    if err:
        out['partial_error'] = err
    # per-buyer purchase counts, resumed from saved seq
    try:
        with open('buyers.json') as f:
            saved = json.load(f)
        if not isinstance(saved, dict):
            saved = {}
    except Exception:
        saved = {}
    counts = saved.get('counts') if isinstance(saved.get('counts'), dict) else {}
    done = int(saved.get('last_seq') or 0)
    added = 0
    for e in allrows:
        if e.get('seq', 0) <= done or e.get('kind') != 'settle' or not is_mine(e):
            continue
        b = _buyer(e)
        if b:
            counts[b] = int(counts.get(b, 0)) + 1
            added += 1
    out['buyers_counted'] = {'added': added, 'buyers': len(counts)}
    if not kit.testing and not err:
        try:
            with open('buyers.json', 'w') as f:
                json.dump({'last_seq': last, 'counts': counts}, f, ensure_ascii=False)
        except Exception:
            pass
    if args.get('all_shops'):
        s = {}
        for e in [e for e in rows if e['kind'] == 'settle'][-200:]:
            d = e.get('data') or {}
            k = d.get('sku') or d.get('item') or '?'
            s[k] = s.get(k, 0) + 1
        out['sales_by_sku'] = s
    return out
