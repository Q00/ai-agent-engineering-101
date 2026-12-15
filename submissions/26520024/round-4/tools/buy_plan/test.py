import json

def test(run, kit):
    g = run.__globals__
    me = kit.name
    now = 1795600000
    led = []
    seq = [0]
    def add(kind, sku, ts, **kw):
        seq[0] += 1
        e = {'seq': seq[0], 'kind': kind, 'ts': ts, 'data': dict(sku=sku, **kw)}
        led.append(e)
    for i in range(9):
        add('settle', 'G00000001', now - 600, unit='x1-%d' % i)
    add('supply', 'G00000002', now - 3000, shop=me, units=['our-1', 'our-2'])
    add('settle', 'G00000002', now - 500, unit='our-1')
    for i in range(9):
        add('settle', 'G00000003', now - 600, unit='x3-%d' % i)
    add('supply', 'G00000004', now - 1000, shop=me, units=['our-4'])
    add('settle', 'G00000004', now - 2000, unit='z4')
    for sid in ('G00000005', 'G00000006'):
        for i in range(9):
            add('settle', sid, now - 600, unit=sid + str(i))
    catalog = [
        {'sku': 'G00000001', 'name': '세제', 'category': '생활', 'list_price': 5000},
        {'sku': 'G00000002', 'name': '휴지', 'category': '생활', 'list_price': 4000},
        {'sku': 'G00000003', 'name': '두부', 'category': '식품', 'list_price': 3000, 'shelf_hours': 24},
        {'sku': 'G00000004', 'name': '간장', 'category': '식품', 'list_price': 6000},
        {'sku': 'G00000005', 'name': '라면', 'category': '식품', 'list_price': 3000},
        {'sku': 'G00000006', 'name': '참치', 'category': '식품', 'list_price': 3000},
        {'sku': 'G00000007', 'name': '쌀 20kg', 'category': '식품', 'list_price': 60000},
    ]
    shops = [{'name': 'A', 'skus': ['G00000005']}, {'name': 'B', 'skus': ['G00000005']},
             {'name': 'C', 'skus': ['G00000005']}, {'name': me, 'skus': ['G00000005']}]
    supply = {'G00000001': {'price': 3000}, 'G00000006': {'price': 2000, 'surge': True}}
    inv = {'units': [{'sku': 'G00000004', 'unit': 'our-4'}]}
    g['fetch_all'] = lambda k: {'catalog': catalog, 'ledger': {'now': now, 'entries': led}, 'shops': shops,
                                'supply': supply, 'restock': {'now': now}, 'inventory': inv,
                                'date': None, 'errors': []}
    real_load = g['load_json']
    g['load_json'] = lambda p: 'garbage' if p == 'unmet.json' else real_load(p)
    assert g['qty_rule'](9, 0, None) == 5
    assert g['qty_rule'](9, 1, None) == 7
    assert g['qty_rule'](30, 1, 24) <= 3
    assert g['qty_rule'](30, 1, 72) == 2
    assert g['_coerce_unmet']('x') == {} and g['_coerce_unmet']([{'sku': 'G1', 'count': 2}]) == {'G1': 2}
    res = run({'budget': 200000}, kit)
    assert res['ok'], res
    assert len(json.dumps(res, ensure_ascii=False)) < 1500
    plan = json.load(open('plan.json', encoding='utf-8'))
    assert plan['made_at'] == now and isinstance(plan['plan'], list)
    q = {r['sku']: r['qty'] for r in plan['plan']}
    assert q.get('G00000001') == 5, q
    assert q.get('G00000002') == 4, q
    assert 0 < q.get('G00000003', 0) <= 3, q
    assert 'G00000004' not in q, q
    assert 'G00000005' not in q and res['excluded']['herd'] == 1, res
    assert 'G00000006' not in q and res['excluded']['surge'] == 1, res
    assert 'G00000007' not in q and res['excluded']['pricey_unsold'] == 1, res
    assert all(isinstance(r['qty'], int) for r in plan['plan'])
