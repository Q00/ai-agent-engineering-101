def test(run, kit):
    me = kit.name
    w = 'https://a.x'
    R = [{'kind': 'join', 'data': {'name': me, 'url': w}}, {'kind': 'supply', 'data': {'shop': me, 'qty': 1, 'total': 1000, 'units': ['u1']}}, {'kind': 'settle', 'data': {'shop': w + '/', 'unit': 'u1', 'sku': 'S', 'amount': 2000}}, {'kind': 'settle', 'data': {'shop': 'https://b.x', 'unit': 'u9', 'amount': 5000}}, {'kind': 'expire', 'data': {'shop': me, 'cost': 500}}]
    o = run({'test_rows': R}, kit)
    assert o['sales'] == 1 and o['gross'] == 2000 and o['net_known'] == 770 and o['expired_cost'] == 500, o
    S = R + [{'seq': 7, 'kind': 'settle', 'data': {'order': 'o1', 'shop': w, 'sealed': 'h'}}, {'seq': 8, 'kind': 'settle', 'data': {'order': 'o2', 'shop': 'https://b.x', 'sealed': 'h2'}}]
    o = run({'test_rows': S, 'test_sealed': {'7': {'shop': w, 'unit': 'u1', 'sku': 'S', 'amount': 3000, 'buyer': '김손님-1a2b'}}}, kit)
    assert o['sales'] == 2 and o['gross'] == 5000 and o['items'][-1] == ['S', 3000] and o['buyers'] == {'김손님-1a2b': 1}, o
    return True
