import time

def test(run, kit):
    assert run({}, kit)['ok']
    now = int(time.time())
    def U(i, sku, name, cat, lp):
        return {'unit': 'u%d' % i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': int(lp * 0.5),
                'supplied_at': now - 3600, 'expires_at': now + 20 * 86400, 'grade': 'A', 'cert': {'unit': 'u%d' % i, 'grade': 'A'}}
    units = [U(1, 'G0000a001', '2026년 햅쌀 씻어나온쌀 5kg', '식품>곡물>쌀', 30000), U(2, 'G0000a002', '상주 곶감약과 선물세트 30gx32개', '식품>간식>전통과자', 20000),
             U(3, 'G0000a003', '종가 포기김치 1kg', '식품>반찬>김치', 12000)]
    args = {'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시험손님', 'task_id': 't', 'context_id': 'c', 'history': [], '_units': units, '_shelf': {u['sku']: 720 for u in units}, '_sess': {}, '_past': []}
    ns = {}
    exec(open('tools/a2a_new/logic.py').read(), ns)
    r = ns['run'](dict(args), kit)
    assert 'G0000a001' in str(r) or '씻어나온쌀' in str(r), 'a2a_new: ' + str(r)[:500]
    ns2 = {}
    exec(open('tools/shop_a2a/logic.py').read(), ns2)
    r = ns2['run'](dict(args), kit)
    assert isinstance(r, dict) and r.get('reply') and (r.get('data') or {}).get('checkout_jwt') or (r.get('data') or {}).get('checkouts'), 'shop_a2a: ' + str(r)[:400]
