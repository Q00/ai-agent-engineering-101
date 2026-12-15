import json, unicodedata
import httpx

NAME_KEYS = ('shop', 'shop_name', 'seller')
UNIT_KEYS = ('unit', 'units', 'unit_ids', 'ids')


def norm(s):
    if not isinstance(s, str):
        return ''
    return ''.join(unicodedata.normalize('NFC', s).split())


def fetch_ledger(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/ledger?after=-2000', timeout=20)
    except Exception as e:
        return None, {'ok': False, 'status': None, 'error': 'network: %s' % e}
    if r.status_code != 200:
        return None, {'ok': False, 'status': r.status_code, 'error': r.text[:300]}
    try:
        return r.json(), None
    except Exception as e:
        return None, {'ok': False, 'status': 200, 'error': 'bad json: %s' % e}


def entries_of(body):
    if isinstance(body, list):
        return [e for e in body if isinstance(e, dict)]
    if isinstance(body, dict):
        for k in ('entries', 'ledger', 'items'):
            v = body.get(k)
            if isinstance(v, list):
                return [e for e in v if isinstance(e, dict)]
    return []


def collect_ids(v, out):
    if isinstance(v, (str, int)) and not isinstance(v, bool):
        out.add(str(v))
    elif isinstance(v, list):
        for x in v:
            collect_ids(x, out)
    elif isinstance(v, dict):
        for k in UNIT_KEYS + ('id',):
            if k in v:
                collect_ids(v[k], out)


def layers(e):
    d = e.get('data')
    return [e, d] if isinstance(d, dict) else [e]


def kind_of(e):
    return str(e.get('kind') or e.get('type') or '')


def to_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        try:
            return int(float(v.strip()))
        except Exception:
            return None
    return None


def net_of(p):
    return p - (p * 1) // 100 - 210


def short(e):
    s = json.dumps(e, ensure_ascii=False)
    return s[:300]


def run(args, kit):
    body, err = fetch_ledger(kit)
    if err:
        return err
    ents = entries_of(body)
    me = norm(kit.name)
    kinds_sample, shop_names, ours_raw = {}, {}, []
    tss = []
    units = set()
    for e in ents:
        k = kind_of(e)
        if len(kinds_sample.setdefault(k, [])) < 3:
            kinds_sample[k].append(short(e))
        s = json.dumps(e, ensure_ascii=False)
        if ('Daintlab' in s or '\uc815\uc9c1\ud55c' in s) and len(ours_raw) < 20:
            ours_raw.append(s[:300])
        if e.get('ts') is not None:
            tss.append(e.get('ts'))
        names = []
        for L in layers(e):
            for nk in NAME_KEYS:
                v = L.get(nk)
                if isinstance(v, str):
                    names.append(v)
                    shop_names[v] = shop_names.get(v, 0) + 1
        if k == 'supply' and me and any(norm(n) == me for n in names):
            for L in layers(e):
                for uk in UNIT_KEYS:
                    if uk in L:
                        collect_ids(L[uk], units)
    sales, seen, skipped = [], set(), 0
    for e in ents:
        if kind_of(e) != 'settle':
            continue
        d = e.get('data') if isinstance(e.get('data'), dict) else {}
        u = d.get('unit', e.get('unit'))
        if u is None or str(u) not in units:
            continue
        key = (e.get('seq'), str(u))
        if key in seen:
            continue
        seen.add(key)
        p = None
        for src in (d, e):
            for pk in ('amount', 'price'):
                if p is None and src.get(pk) is not None:
                    p = to_int(src.get(pk))
        if p is None:
            skipped += 1
            continue
        sku = d.get('sku') or d.get('item') or e.get('sku') or e.get('item')
        sales.append({'seq': e.get('seq'), 'ts': e.get('ts'), 'sku': sku, 'price': p, 'net': net_of(p), 'unit': str(u)})
    sales.sort(key=lambda s: (to_int(s['seq']) is None, to_int(s['seq']) or 0))
    by_sku = {}
    for s in sales:
        b = by_sku.setdefault(str(s['sku']), {'n': 0, 'gross': 0, 'net': 0})
        b['n'] += 1
        b['gross'] += s['price']
        b['net'] += s['net']
    try:
        oldest, newest = (min(tss), max(tss)) if tss else (None, None)
    except Exception:
        oldest, newest = tss[0], tss[-1]
    top_names = dict(sorted(shop_names.items(), key=lambda kv: -kv[1])[:30])
    out = {
        'ok': bool(units), 'warning': None if units else 'zero_units_found',
        'count': len(ents), 'oldest_ts': oldest, 'newest_ts': newest,
        'our_units_count': len(units), 'sales_count': len(sales), 'skipped_no_price': skipped,
        'revenue_gross': sum(s['price'] for s in sales), 'revenue_net': sum(s['net'] for s in sales),
        'by_sku': by_sku, 'sales': sales[-25:][::-1], 'me_norm': me,
        'shop_names': top_names, 'ours_raw': ours_raw, 'kinds_sample': kinds_sample,
    }
    return out
