import json, os, time, hashlib
P_HOLD = 'state/a2a_holds.json'
P_SESS = 'state/a2a_sess.json'
P_INV = 'state/a2a_inv.json'
P_SHELF = 'state/a2a_shelf.json'
P_OFF = 'state/offers.jsonl'
P_REQ = 'state/requests.jsonl'


def st_load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except Exception:
        return default


def st_save(kit, path, obj):
    if getattr(kit, 'testing', False):
        return
    try:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        tmp = '%s.tmp%d' % (path, os.getpid())
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def st_append(kit, path, obj):
    if getattr(kit, 'testing', False):
        return
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(obj, ensure_ascii=False) + '\n')
    except Exception:
        pass


def st_params():
    return st_load('ops/params.json', {})


def st_auth(kit):
    return {'authorization': 'Bearer ' + kit.token('shop')}


def st_inventory(kit):
    import httpx, threading
    c = st_load(P_INV, {})
    try:
        age = time.time() - float(c.get('t', 0))
    except Exception:
        age = 1e9
    if age < 10 and isinstance(c.get('inv'), dict):
        return c['inv']
    box = {}
    def _get():
        try:
            r = httpx.get(kit.market + '/api/inventory', headers=st_auth(kit), timeout=httpx.Timeout(2.0, connect=1.0))
            r.raise_for_status()
            box['inv'] = r.json()
        except Exception as e:
            box['err'] = e
    th = threading.Thread(target=_get, daemon=True)
    th.start()
    th.join(2.5)
    if isinstance(box.get('inv'), dict):
        st_save(kit, P_INV, {'t': time.time(), 'inv': box['inv']})
        return box['inv']
    if age < 60 and isinstance(c.get('inv'), dict):
        return c['inv']
    if 'err' in box:
        raise box['err']
    raise TimeoutError('inventory slow')


def st_shelf(kit, force=False):
    c = st_load(P_SHELF, {})
    m = c.get('m') if isinstance(c.get('m'), dict) else {}
    try:
        fresh = time.time() - float(c.get('t', 0)) < 86400
    except Exception:
        fresh = False
    if m and fresh and not force:
        return m
    try:
        import httpx
        r = httpx.get(kit.market + '/api/catalog', timeout=12)
        rows = r.json()
        if isinstance(rows, dict):
            rows = rows.get('items') or rows.get('catalog') or []
        m2 = {}
        for x in rows:
            if isinstance(x, dict) and x.get('sku') and x.get('shelf_hours') is not None:
                m2[x['sku']] = x['shelf_hours']
        if m2:
            st_save(kit, P_SHELF, {'t': time.time(), 'm': m2})
            return m2
    except Exception:
        pass
    return m


def st_arm(who):
    return int(hashlib.md5(str(who or '').encode()).hexdigest()[:8], 16) % 2


def st_holds(now=None):
    now = now or time.time()
    h = st_load(P_HOLD, {})
    out = {}
    for u, v in h.items():
        try:
            if isinstance(v, dict) and float(v.get('until', 0)) > now:
                out[u] = {'who': str(v.get('who', '')), 'until': float(v['until'])}
        except Exception:
            continue
    return out


def st_held_by_other(holds, unit, who):
    v = holds.get(unit)
    return bool(v) and v.get('who') != str(who or '')


def st_hold(kit, holds, unit, who, secs, now=None):
    now = now or time.time()
    for u in [u for u, v in holds.items() if v.get('who') == str(who or '') and u != unit]:
        pass
    holds[unit] = {'who': str(who or ''), 'until': now + float(secs)}
    st_save(kit, P_HOLD, holds)
    return holds


def st_sess_all():
    s = st_load(P_SESS, {})
    now = time.time()
    out = {}
    for k, v in s.items():
        try:
            if isinstance(v, dict) and now - float(v.get('t', 0)) < 6 * 3600:
                out[k] = v
        except Exception:
            continue
    return out


def st_sess(who):
    v = st_sess_all().get(str(who or ''), {})
    if not isinstance(v.get('list'), list):
        v['list'] = []
    if not isinstance(v.get('disc'), dict):
        v['disc'] = {}
    return v


def st_sess_put(kit, who, sess):
    a = st_sess_all()
    sess['t'] = time.time()
    a[str(who or '')] = sess
    st_save(kit, P_SESS, a)


def run(args, kit):
    op = (args or {}).get('op', 'check')
    if op == 'refresh':
        m = st_shelf(kit, force=True)
        return {'ok': bool(m), 'skus': len(m)}
    h = {}
    h = st_hold(kit, h, 'u1', 'alice', 240, now=1000)
    a = st_held_by_other(h, 'u1', 'bob')
    b = st_held_by_other(h, 'u1', 'alice')
    s = st_sess('nobody-x')
    return {'ok': a and not b and st_arm('x') in (0, 1) and s['list'] == [], 'arm_x': st_arm('x')}
