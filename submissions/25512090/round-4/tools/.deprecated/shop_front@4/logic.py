import httpx, datetime

def _get(kit, path, auth=False):
    headers = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
    r = httpx.get(kit.market.rstrip('/') + path, headers=headers, timeout=20)
    if r.status_code != 200:
        return None
    return r.json()

def _price_map(kit):
    body = _get(kit, '/api/catalog')
    if body is None:
        return {}
    items = body.get('catalog', []) if isinstance(body, dict) else body
    return {it.get('sku'): it.get('list_price') for it in items}

def run(args, kit):
    text = (args.get('text') or '').strip()
    inv = _get(kit, '/api/inventory', auth=True)
    if inv is None:
        return {'reply': '지금은 재고 조회가 안 됩니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    groups = {}
    for u in inv.get('units', []):
        key = (u.get('sku'), u.get('grade') or '', u.get('expires_at'))
        g = groups.get(key)
        if g is None:
            g = {'sku': key[0], 'name': u.get('name') or '', 'count': 0, 'expires_at': key[2], 'grade': key[1]}
            groups[key] = g
        g['count'] += 1
    if any(k in text for k in ['재고', '있', '뭐', '가격', '얼마']):
        if not groups:
            return {'reply': '지금 재고는 없습니다. 원하시는 물건을 말씀해 주시면 도매에서 구해 드릴 수 있는지 확인해 드리겠습니다.', 'state': 'input_required'}
        prices = _price_map(kit)
        lines, rows = [], []
        for g in groups.values():
            price = prices.get(g['sku'])
            price_txt = ('%d원' % price) if isinstance(price, (int, float)) else '가격 확인 필요'
            exp = datetime.datetime.fromtimestamp(g['expires_at']).strftime('%Y-%m-%d') if g['expires_at'] else '해당 없음'
            lines.append('%s - %d개, 판매가 %s, 유통기한 %s, 등급 %s' % (g['name'], g['count'], price_txt, exp, g['grade']))
            rows.append({'sku': g['sku'], 'name': g['name'], 'count': g['count'], 'price': price, 'expires': exp, 'grade': g['grade']})
        reply = '현재 재고입니다.\n' + '\n'.join(lines)
        return {'reply': reply, 'state': 'input_required', 'data': {'stock': rows}}
    return {'reply': '재고 조회, 가격 문의, 특별 주문 중 무엇을 원하시는지 말씀해 주세요.', 'state': 'input_required'}
