def test(run, kit):
    me = kit.address('shop'); W = '0x' + 'a' * 40
    cat = {'products': {'finance': {'price': 21000, 'base_price': 20000}, 'demand': {'price': 41000, 'not_for': ['RIV']}, 'bundle': {'price': 62000, 'base_price': 60000}}, 'shop_wallets': {'shopx': W, 'RIV': '0x' + 'b' * 40}}
    g = '0x' + '1' * 64; f = '0x' + '2' * 64
    T = {'_cat': cat, '_files': {'finance': {'x': 1}}, '_tx': {g: {'from': W, 'to': me, 'wei': 21000 * 10 ** 15, 'data': 'info:finance'}, f: {'from': '0x' + 'c' * 40, 'to': me, 'wei': 21000 * 10 ** 15, 'data': 'info:finance'}}}
    h = lambda t, w: run({'_f': 'in_handle', 'a': {'text': t, 'claimed_from': w}, 'tst': T}, kit)['r']
    assert h('쌀 있나요?', '손님1') is None
    assert '정보 창구' in h('자료 뭐 있나요', 'shopx')['reply']
    assert h('tx ' + f, 'shopx')['state'] == 'rejected'
    r = h('tx ' + g, 'shopx')
    assert r['state'] == 'completed' and r['data']['content']['finance'] == {'x': 1}
    r2 = h(g, 'shopx')
    assert 'data' not in r2 and '이미' in r2['reply']
    assert run({'_f': 'in_price', 'a': [cat, 'RIV', 'demand']}, kit)['r'] is None
    assert run({'_f': 'in_price', 'a': [cat, 'RIV', 'bundle']}, kit)['r'] == 41333
