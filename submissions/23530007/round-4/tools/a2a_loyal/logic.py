import json, os, time
LO_F = 'state/a2a_buyers.json'
LO_P = 'state/sales_private.jsonl'


def _lo_load():
    try:
        with open(LO_F, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _lo_mine(kit, shop):
    s = str(shop or '').rstrip('/')
    me = str(getattr(kit, 'shop_url', '') or '').rstrip('/')
    nm = str(getattr(kit, 'name', '') or '')
    if not s:
        return False
    return bool((me and (me in s or s in me)) or (nm and nm in s))


def _lo_add(b, x):
    k = str(x.get('buyer') or '').lower().strip()
    s = x.get('sku')
    if not k or not isinstance(s, str):
        return
    old = [e for e in b.get(k, []) if isinstance(e, list) and e and e[0] != s]
    b[k] = ([[s, str(x.get('name') or '')[:40]]] + old)[:6]


def _lo_priv(b, pn):
    try:
        lines = open(LO_P, encoding='utf-8').read().splitlines()
    except Exception:
        return pn
    if pn > len(lines):
        pn = 0
    for ln in lines[pn:]:
        try:
            r = json.loads(ln)
            x = r.get('data') if isinstance(r.get('data'), dict) else {}
            if r.get('kind', 'settle') == 'settle':
                _lo_add(b, x)
        except Exception:
            pass
    return len(lines)


def lo_refresh(kit, tmo=1.0, force=False):
    d = _lo_load()
    b = d.get('b') if isinstance(d.get('b'), dict) else {}
    try:
        t0 = float(d.get('t') or 0)
    except Exception:
        t0 = 0
    if getattr(kit, 'testing', False) or (not force and time.time() - t0 < 120):
        return b
    seq = d.get('seq')
    seq = int(seq) if isinstance(seq, (int, float)) and seq > 0 else 0
    pn = d.get('pn')
    pn = int(pn) if isinstance(pn, (int, float)) and pn > 0 else 0
    rows = []
    try:
        import httpx
        r = httpx.get(kit.market + '/api/ledger?after=' + (str(seq) if seq else '-500'), timeout=tmo)
        rows = r.json()
        if isinstance(rows, dict):
            rows = rows.get('rows') or rows.get('items') or []
    except Exception:
        rows = []
    mx = seq
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        try:
            mx = max(mx, int(r.get('seq') or 0))
        except Exception:
            pass
        x = r.get('data') if isinstance(r.get('data'), dict) else {}
        if r.get('kind') != 'settle' or 'sealed' in x or not _lo_mine(kit, x.get('shop')):
            continue
        _lo_add(b, x)
    pn = _lo_priv(b, pn)
    out = {'t': time.time(), 'seq': mx, 'pn': pn, 'b': b}
    tmp = LO_F + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False)
    os.replace(tmp, LO_F)
    return b


def lo_past(kit, who, tmo=1.0):
    w = str(who or '').lower().strip()
    if len(w) < 2:
        return []
    try:
        b = lo_refresh(kit, tmo)
    except Exception:
        b = _lo_load().get('b') or {}
    if not isinstance(b, dict):
        return []
    if w in b:
        return b[w]
    for k, v in b.items():
        if len(k) >= 3 and (k in w or w in k):
            return v
    return []


def lo_unit(past, avail, skip=()):
    for e in past or []:
        try:
            s = e[0]
        except Exception:
            continue
        if s in skip:
            continue
        u = next((x for x in avail if x.get('sku') == s), None)
        if u:
            return u
    return None


def lo_line(u, price):
    return ' 지난번 사신 %s도 있어요 (%s원).' % (str(u.get('name') or '')[:30], format(int(price), ','))


def run(args, kit):
    u = lo_unit([['G1', 'x'], ['G2', 'y']], [{'sku': 'G2', 'name': '계란'}])
    return {'ok': bool(u) and '계란' in lo_line(u, 6400)}
