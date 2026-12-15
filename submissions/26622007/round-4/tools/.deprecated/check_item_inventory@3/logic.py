"""check_item_inventory: our real units of one SKU (unit, grade, expiry, cost) from the shop's /api/inventory, the
same signed-in lookup shop_snapshot makes (v1/v2 got 401 and the agent read it as no stock). args {sku}."""
import httpx


def inventory(kit, args):
    if kit.testing:
        return args.get('_inventory') or {'units': []}
    auth = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=12, follow_redirects=True) as c:
        r = c.get(kit.market.rstrip('/') + '/api/inventory', headers=auth)
    if r.status_code != 200:
        raise RuntimeError('inventory HTTP %d' % r.status_code)
    return r.json()


def run(args, kit):
    sku = str(args.get('sku') or '').strip()
    try:
        inv = inventory(kit, args)
    except Exception as e:
        return {'ok': False, 'error': '재고 조회 실패(재고 0이 아님, shop_snapshot으로 다시 확인): ' + str(e)[:80]}
    units = [u for u in inv.get('units') or [] if isinstance(u, dict) and (not sku or u.get('sku') == sku)]
    return {'ok': True, 'sku': sku, 'count': len(units),
            'items': [{k: u.get(k) for k in ('unit', 'sku', 'name', 'grade', 'expires_at', 'cost', 'list_price')}
                      for u in units]}
