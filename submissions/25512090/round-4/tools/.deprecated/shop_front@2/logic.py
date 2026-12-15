import httpx, datetime

def _inventory(kit):
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(base + '/api/inventory', headers=headers, timeout=20)
    if r.status_code != 200:
        return None
    return r.json()

def _catalog_price(kit, sku):
    base = kit.market.rstrip('/')
    r = httpx.get(base + '/api/catalog', timeout=20)
    if r.status_code != 200:
        return None
    items = r.json().get('catalog', []) if isinstance(r.json(), dict) else r.json()
    for it in items:
        if it.get('sku') == sku:
            return it.get('list_price')
    return None

def run(args, kit):
    text = (args.get('text') or '').strip()
    inv = _inventory(kit)
    if inv is None:
        return {'reply': '지금은 재고 조회가 안 됩니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    units = inv.get('units', [])
    groups = {}
    for u in units:
        g = groups.setdefault(u.get('sku'), {'sku': u.get('sku'), 'name': u.get('name'), 'count': 0, 'expires_at': u.get('expires_at'), 'grade': u.get('grade')})
        g['count'] += 1
    if any(k in text for k in ['재고', '있', '뭐', '가격', '얼마']):
        if not groups:
            return {'reply': '지금 재고는 없습니다. 원하시는 물건을 말씀해 주시면 도매에서 구해 드릴 수 있는지 확인해 드리겠습니다.', 'state': 'input_required'}
        lines = []
        rows = []
        for g in groups.values():
            price = _catalog_price(kit, g['sku'])
            exp = datetime.datetime.fromtimestamp(g['expires_at']).strftime('%Y-%m-%d') if g['expires_at'] else '미정'
            lines.append('%s - %d개, 판매가 %s원, 유통기한 %s, 등급 %s' % (g['name'], g['count'], price, exp, g['grade']))
            rows.append({'sku': g['sku'], 'name': g['name'], 'count': g['count'], 'price': price, 'expires': exp, 'grade': g['grade']})
        return {'reply': '현재 재고입니다.\n' + '\n'.join(lines), 'state': 'input_required', 'data': {'stock': rows}}
    return {'reply': '재고 조회, 가격 문의, 특별 주문 중 무엇을 원하시는지 말씀해 주세요.', 'state': 'input_required'}
