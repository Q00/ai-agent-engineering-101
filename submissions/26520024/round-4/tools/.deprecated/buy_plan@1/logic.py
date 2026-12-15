import json
import os
import httpx

WORDS = ['쌀', '라면', '계란', '우유', '두부', '휴지', '세제', '생수']
HERD = ['G00b8acf0', 'G0132317a', 'G13e9d565']
QTY = 4
CAP = 120000
MAX_SKUS = 6


def _items(body):
    if isinstance(body, list):
        return [x for x in body if isinstance(x, dict)]
    if isinstance(body, dict):
        for k in ('items', 'catalog', 'products', 'data'):
            v = body.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
            if isinstance(v, dict):
                r = _items(v)
                if r:
                    return r
    return []


def _surge(body):
    out = set()

    def add(v):
        if isinstance(v, str):
            out.add(v)
        elif isinstance(v, dict):
            s = v.get('sku')
            if isinstance(s, str):
                out.add(s)

    if isinstance(body, list):
        for v in body:
            add(v)
    elif isinstance(body, dict):
        for k in ('surge', 'surge_skus', 'surging', 'skus'):
            v = body.get(k)
            if isinstance(v, list):
                for x in v:
                    add(x)
            elif isinstance(v, dict):
                for x in v:
                    out.add(x)
    return out


def _num(x):
    try:
        if isinstance(x, bool):
            return None
        return float(x)
    except Exception:
        return None


def build_plan(items, surge, excluded=HERD):
    skip = set(excluded) | set(surge)
    plan = []
    used = set()
    for w in WORDS:
        if len(plan) >= MAX_SKUS:
            break
        for it in items:
            sku = it.get('sku')
            name = it.get('name')
            if not isinstance(sku, str) or not isinstance(name, str):
                continue
            if w not in name or sku in skip or sku in used:
                continue
            price = _num(it.get('list_price'))
            if price is None or price <= 0:
                continue
            if price * QTY * 1.0 > CAP:
                continue
            used.add(sku)
            plan.append({'sku': sku, 'name': name, 'category': it.get('category'),
                         'list_price': it.get('list_price'), 'qty': QTY})
            break
    return plan


def _get(path):
    r = httpx.get(kit_market[0].rstrip('/') + path, timeout=20)
    if r.status_code != 200:
        return None, 'HTTP %s on %s' % (r.status_code, path)
    try:
        return r.json(), None
    except Exception:
        return None, 'bad JSON on %s' % path


kit_market = ['']


def run(args, kit):
    kit_market[0] = kit.market
    warnings = []
    try:
        cat, err = _get('/api/catalog')
        if err:
            return {'ok': False, 'error': err}
        items = _items(cat)
        if not items:
            return {'ok': False, 'error': 'catalog empty or unrecognised shape'}
        surge = set()
        try:
            sp, err = _get('/api/supply-prices')
            if err:
                warnings.append(err)
            else:
                surge = _surge(sp)
        except Exception as e:
            warnings.append('supply-prices: %s' % e)
        plan = build_plan(items, surge)
    except Exception as e:
        return {'ok': False, 'error': 'request failed: %s' % e}
    try:
        try:
            base = os.path.dirname(os.path.abspath(__file__))
        except NameError:
            base = '.'
        with open(os.path.join(base, 'plan.json'), 'w', encoding='utf-8') as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
    except Exception as e:
        warnings.append('plan.json not written: %s' % e)
    return {'ok': True, 'plan': plan, 'skipped_surge': sorted(surge), 'warnings': warnings}
