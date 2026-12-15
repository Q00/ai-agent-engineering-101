import time, json, os
exec(open('state/a2a_price_base.py', encoding='utf-8').read(), globals())
_BASE_MATCH = pr_match
_RIV = {}
_OUR = 'reflects-pairs-adaptation-rico'


def _rival():
    if _RIV.get('t', 0) > time.time() - 90:
        return _RIV.get('d') or {}
    d = None
    try:
        c = json.load(open('state/rival.json', encoding='utf-8'))
        if time.time() - float(c.get('t', 0)) < 120 and isinstance(c.get('d'), dict):
            d = c['d']
    except Exception:
        pass
    if d is None:
        d = {}
        try:
            import httpx
            rows = httpx.get('https://market.ourolabs.ai/api/ledger?after=-500', timeout=1.5).json()
            now = time.time()
            for r in rows if isinstance(rows, list) else []:
                if not isinstance(r, dict) or r.get('kind') != 'settle':
                    continue
                x = r.get('data') or {}
                if _OUR in str(x.get('shop', '')):
                    continue
                if float(r.get('ts') or 0) < now - 21600:
                    continue
                s = x.get('sku')
                a = int(x.get('amount') or 0)
                if not s or a <= 0:
                    continue
                d[s] = a
                d['%s:%s' % (s, x.get('grade') or '')] = a
            if not globals().get('_TESTING'):
                tmp = 'state/rival.json.tmp'
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump({'t': now, 'd': d}, f)
                os.replace(tmp, 'state/rival.json')
        except Exception:
            pass
    _RIV['t'] = time.time()
    _RIV['d'] = d
    return d


def pr_match(unit, grade, P):
    tg = _BASE_MATCH(unit, grade, P)
    try:
        lp = float(unit.get('list_price') or 0)
        d = _rival()
        s = unit.get('sku')
        a = d.get('%s:%s' % (s, grade)) or d.get(s)
        if a and lp:
            r = a / lp
            tg = r if tg is None else min(tg, r)
    except Exception:
        pass
    return tg


def run(args, kit):
    globals()['_TESTING'] = bool(getattr(kit, 'testing', False))
    u = {'sku': 'GT', 'list_price': 10000, 'cost': 3000, 'grade': 'C', 'kind': 'food', 'expires_at': time.time() + 30 * 3600, 'supplied_at': time.time()}
    q = pr_quote(u, {}, 0, {}, time.time())
    return {'match': pr_match(u, 'C', {}), 'price': q.get('price'), 'floor': q.get('floor')}
