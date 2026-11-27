import time, json, os
exec(open('state/a2a_price_base.py', encoding='utf-8').read(), globals())
_BASE_MATCH = pr_match
_BASE_Q = pr_quote
_RIV = {}
_INVC = {}
_LOCK = {}
_OUR = 'reflects-pairs-adaptation-rico'
P_LOCK = 'state/price_lock.json'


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


def _gr(u):
    return str(u.get('grade') or 'B')[:1].upper()


def _units():
    if _INVC.get('t', 0) > time.time() - 10:
        return _INVC.get('u') or []
    us = []
    try:
        c = json.load(open('state/a2a_inv.json', encoding='utf-8'))
        us = ((c.get('inv') or {}).get('units')) or []
    except Exception:
        us = []
    _INVC['t'], _INVC['u'] = time.time(), us if isinstance(us, list) else []
    return _INVC['u']


def pr_avgcost(unit):
    try:
        s, g = unit.get('sku'), _gr(unit)
        cs = [float(u.get('cost') or 0) for u in _units() if isinstance(u, dict) and u.get('sku') == s and _gr(u) == g and float(u.get('cost') or 0) > 0]
        return sum(cs) / len(cs) if cs else None
    except Exception:
        return None


def _locks(now):
    if not _LOCK.get('ld'):
        try:
            d = json.load(open(P_LOCK, encoding='utf-8'))
            if isinstance(d, dict):
                _LOCK.update({k: v for k, v in d.items() if isinstance(v, list) and len(v) == 2})
        except Exception:
            pass
        _LOCK['ld'] = 1
    return _LOCK


def _lock_save(now, hold):
    if globals().get('_TESTING'):
        return
    try:
        d = {k: v for k, v in _LOCK.items() if k != 'ld' and now - float(v[1]) < hold}
        tmp = P_LOCK + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(tmp, P_LOCK)
    except Exception:
        pass


def _cprice(unit, q, params):
    try:
        if _gr(unit) != 'C':
            return q
        c = float(unit.get('cost') or 0)
        lp = int(unit.get('list_price') or 0)
        P = params if isinstance(params, dict) else {}
        r = float(_g(P, ['clear', 'c_any_ratio'], 0.6) or 0.6)
        p = max(int(round(c * r / 10.0)) * 10, 100)
        if lp and p > lp:
            p = lp
        q = dict(q, price=p, floor=p, clear=True, cheap=True)
        if lp:
            q['m'] = round(p / float(lp), 3)
    except Exception:
        pass
    return q


def pr_quote(unit, shelf_map, arm, params, now=None):
    now = now or time.time()
    if _gr(unit) == 'C':
        try:
            return _cprice(unit, _BASE_Q(unit, shelf_map, arm, params, now), params)
        except Exception:
            pass
    try:
        c = float(unit.get('cost') or 0)
        ac = pr_avgcost(unit)
        u2 = dict(unit)
        if ac:
            u2['cost'] = ac
        q = _BASE_Q(u2, shelf_map, arm, params, now)
    except Exception:
        return _BASE_Q(unit, shelf_map, arm, params, now)
    try:
        lh = q.get('left_h')
        last = bool(q.get('fresh')) and lh is not None and lh < 6
        own = 1 if last else pr_floor(c, 1.0)
        if q['price'] < own:
            q['price'] = own
        hold = float(_g(params if isinstance(params, dict) else {}, ['hold_seconds'], 240) or 240)
        L = _locks(now)
        k = '%s:%s:%s' % (unit.get('sku'), _gr(unit), 1 if arm else 0)
        v = L.get(k)
        if v and now - float(v[1]) < hold and int(v[0]) >= own and not last:
            q['price'] = int(v[0])
        elif not last:
            L[k] = [int(q['price']), now]
            _lock_save(now, hold)
        q['floor'] = min(q.get('floor') or q['price'], q['price'])
    except Exception:
        pass
    return q


def run(args, kit):
    globals()['_TESTING'] = bool(getattr(kit, 'testing', False))
    u = {'sku': 'GT', 'list_price': 10000, 'cost': 3000, 'grade': 'C', 'kind': 'food', 'expires_at': time.time() + 30 * 3600, 'supplied_at': time.time()}
    q = pr_quote(u, {}, 0, {}, time.time())
    return {'price': q.get('price'), 'floor': q.get('floor'), 'clear': q.get('clear')}