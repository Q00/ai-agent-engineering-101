def test(run, kit):
    import json
    now = 1_800_000_000
    inv = {'units': [{'unit': 'u1', 'sku': 'EGG', 'grade': 'B', 'cost': 6300}, {'unit': 'u2', 'sku': 'W', 'grade': 'A'}]}
    r = run({'sku': 'EGG', '_inventory': inv}, kit)
    assert r['ok'] and r['count'] == 1 and r['items'][0]['unit'] == 'u1', r
    assert run({'sku': 'X', '_inventory': inv}, kit)['count'] == 0
    # the whole shop in one answer the agent can read: the kit shows a tool result up to 6,000 characters, and
    # shop_snapshot's raw list (about 500 per unit, certificates included) showed only the first 10 of 60 units
    blob = {'cert': {'unit': 'u', 'sku': 's', 'shop': 'nocha12', 'kind': 'food', 'grade': None}, 'sig': 'x' * 88}
    units = []
    for i in range(20):                                      # 20 SKUs x 3 units, long names
        for j, g in enumerate('ABC'):
            units.append({'unit': 'u-%02d%d' % (i, j), 'sku': 'G%08x' % i, 'grade': g, 'cost': 2000 + 100 * i + j,
                          'name': '정식수입 아주 긴 이름의 먹을거리 %d번 500g 1팩 상온보관 단백질 식단관리' % i, 'kind': 'food',
                          'list_price': 5000, 'expires_at': now + 3600 * (5 + j), 'cert': blob})
    units.append({'unit': 'u-old', 'sku': 'G%08x' % 0, 'grade': 'C', 'cost': 1, 'name': 'x', 'expires_at': now - 60})
    big = {'balance': 4632038, 'restock': {'open': False, 'opens_at': now + 600}, 'units': units}
    r = run({'_inventory': big, '_now': now}, kit)
    assert r['ok'] and r['units'] == 60 and r['expired'] == 1 and r['balance'] == 4632038, r
    assert len(json.dumps(r, ensure_ascii=False)) < 5000, len(json.dumps(r, ensure_ascii=False))
    assert len(r['skus']) == 20 and all(s['count'] == 3 and set(s['grades']) == set('ABC') for s in r['skus']), r['skus'][:2]
    first = [s for s in r['skus'] if s['sku'] == 'G00000000'][0]
    assert first['grades']['C'] == {'n': 1, 'floor': 2442, 'hours_left': 7.0}, first        # 2442 x 0.99 = 2417.58 >= 2002+205+210, 2441 x 0.99 is not; the expired unit is not stock
    # by item name, the way customers and the agent say it; details stay short
    one = run({'sku': '먹을거리 7번', '_inventory': big, '_now': now}, kit)
    assert one['count'] == 3 and {i['sku'] for i in one['items']} == {'G00000007'} and 'cert' not in one['items'][0], one
    assert one['items'][0]['floor'] == 3147 and one['items'][0]['hours_left'] == 5.0, one['items'][0]
    assert run({'sku': 'G00000000', '_inventory': big, '_now': now}, kit)['count'] == 3    # expired unit left out
    many = {'units': [{'unit': 'u%d' % i, 'sku': 'G%08x' % i, 'grade': 'A', 'cost': 1000} for i in range(300)]}
    r = run({'_inventory': many, '_now': now}, kit)                      # more SKUs than fit: cut, and said so
    assert len(json.dumps(r, ensure_ascii=False)) < 5000 and r['units'] == 300 and r['more_skus'] == 300 - len(r['skus']) > 0, r['more_skus']
    # review af47eb54 C1: one-letter staples by name; a miss says how to look again
    shelf = {'units': [{'unit': 'r1', 'sku': 'G0000aaaa', 'grade': 'B', 'cost': 59000, 'name': '[안동농협] 백진주쌀 10kg'},
                       {'unit': 'n1', 'sku': 'G0000bbbb', 'grade': 'A', 'cost': 2000, 'name': '오뚜기 옛날 소면 900g'},
                       {'unit': 's1', 'sku': 'G0000cccc', 'grade': 'A', 'cost': 2000, 'name': '무농약 콩나물 500g', 'expires_at': 0}]}
    assert [i['unit'] for i in run({'sku': '쌀', '_inventory': shelf, '_now': now}, kit)['items']] == ['r1']
    assert [i['unit'] for i in run({'sku': '면', '_inventory': shelf, '_now': now}, kit)['items']] == ['n1']
    miss = run({'sku': '무', '_inventory': shelf, '_now': now}, kit)                  # 무농약 is not 무
    assert miss['count'] == 0 and 'args {}' in miss['note'], miss
    assert run({'_inventory': shelf, '_now': now}, kit)['units'] == 3              # expires_at 0: no date, not expired
    # odd market answers never raise and never grow past what the agent can read
    odd = {'restock': {'open': True, 'x': 'y' * 9000}, 'units': [
        {'unit': 'u' * 5000, 'sku': 'G0000dddd', 'grade': 'A' * 300, 'cost': '12,000원', 'name': '이상한 값', 'list_price': 'z' * 9000},
        {'unit': 'u2', 'sku': 'G0000dddd', 'grade': None, 'cost': None, 'name': None, 'expires_at': True}]}
    for a in ({}, {'sku': 'G0000dddd'}):
        r = run(dict(a, _inventory=odd, _now=now), kit)
        assert r['ok'] and len(json.dumps(r, ensure_ascii=False)) < 5000, (a, len(json.dumps(r, ensure_ascii=False)))
    assert run({'sku': 'g', '_inventory': shelf, '_now': now}, kit)['count'] == 0     # one letter: Korean only (not "900g")
    huge = {'balance': 10 ** 400, 'restock': {'open': True, 'opens_at': float('inf')},
            'units': [{'unit': 'u', 'sku': 'G0000dddd', 'grade': 'A', 'cost': 10 ** 400, 'name': 'x'}]}
    r = run({'_inventory': huge, '_now': now}, kit)
    assert r['ok'] and r['units'] == 1 and r['restock'] == {'open': True}, r
    bad = run({'_inventory': 'not a dict'}, kit)
    assert bad['ok'] is False and '재고 0이 아님' in bad['error'], bad
    return 'ok'
