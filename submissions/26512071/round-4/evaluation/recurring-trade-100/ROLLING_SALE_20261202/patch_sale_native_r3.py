import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from patchlib import patch

patch(Path(__file__).resolve().parent / 'staged' / 'sale_native.py', [
("""def cert_grade_consistent(u):
    \"\"\"Goods: signed cert grade must equal the inventory grade claimed in the JWT; food: cert grade null (derived).\"\"\"
    b = ((u.get('cert') or {}).get('cert') or {})
    return b.get('grade') == u.get('grade') if b.get('kind') == 'goods' else b.get('grade') in (None, u.get('grade'))""",
 """_RANK = {'A': 0, 'B': 1, 'C': 2}


def cert_grade_consistent(u):
    \"\"\"Goods: the JWT claims the CURRENT inventory grade; the signed supply cert grade must be that grade or better
    (goods lose a grade with time after supply - ROLLING_SALE_20261202), never worse. Food: cert grade null (derived).\"\"\"
    b = ((u.get('cert') or {}).get('cert') or {})
    if b.get('kind') == 'goods':
        return b.get('grade') in _RANK and u.get('grade') in _RANK and _RANK[b['grade']] <= _RANK[u['grade']]
    return b.get('grade') in (None, u.get('grade'))


def issuer_first_unit(root, inv, sku, shop, now):
    \"\"\"The unit the IMMUTABLE frozen v9 issuer will pick for sku: the FIRST inventory unit with grade A/B/C, the
    registry kind's expiry rule (goods: expires_at None; food: expires_at > now) and a cert bound to unit/sku/shop.
    Same predicate as the native source (frozen-checkout-v9 + v6 EXPIRY patch). None when no unit qualifies.\"\"\"
    try:
        with open(Path(root) / REGISTRY, encoding='utf-8') as f:
            kind = ((json.load(f).get('checkout_registry') or {}).get(sku) or {}).get('kind')
    except (OSError, ValueError):
        return None
    t = int(now)
    for x in (inv or {}).get('units') or []:
        if not (isinstance(x, dict) and x.get('sku') == sku and x.get('grade') in ('A', 'B', 'C')):
            continue
        e = x.get('expires_at', 'absent')
        if x.get('kind') != kind or not ((kind == 'goods' and e is None)
                                         or (kind == 'food' and type(e) in (int, float) and e > t)):
            continue
        c = x.get('cert')
        if (isinstance(c, dict) and isinstance(c.get('cert'), dict) and isinstance(c.get('sig'), str) and c['sig']
                and c['cert'].get('unit') == x.get('unit') and c['cert'].get('sku') == sku and c['cert'].get('shop') == shop):
            return x.get('unit')
    return None"""),
("""    if any(u.get('unit') != released[sku] for u in units):
        raise Refuse('held_unit_outside_release')       # native would pick the first unit of the SKU
    u = units[0]""",
 """    # The native issuer picks the FIRST eligible unit of the SKU: sell exactly that one (other units of the same SKU wait
    # their turn; ROLLING_SALE_20261202 several-units-per-SKU).
    if issuer_first_unit(root, inv, sku, shop, now) != released[sku]:
        raise Refuse('held_unit_outside_release')
    u = next(x for x in units if x.get('unit') == released[sku])"""),
])
