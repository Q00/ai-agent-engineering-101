def test(run, kit):
    r = {'reply': 'a\n1) x\n2) y\n주문서 2개를 함께 드렸습니다.', 'data': {'checkouts': [{'sku': 'A', 'checkout_jwt': 'j1'}, {'sku': 'B', 'checkout_jwt': 'j2'}]}}
    o = run({'_t': {'text': '2번 주세요'}, '_r': r, '_on': True}, kit)['r']
    assert o['data']['sku'] == 'B' and len(o['data']['checkouts']) == 1 and '함께' not in o['reply']
    o = run({'_t': {'text': '주세요'}, '_r': r, '_on': True}, kit)['r']
    assert o['data']['sku'] == 'A'
    o = run({'_t': {'text': '주세요'}, '_r': r, '_on': False}, kit)['r']
    assert len(o['data']['checkouts']) == 2
    one = {'reply': 'z', 'data': {'sku': 'A', 'checkout_jwt': 'j'}}
    assert run({'_t': {'text': 'x'}, '_r': one, '_on': True}, kit)['r'] == one