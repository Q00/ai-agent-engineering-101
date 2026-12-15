def test(run, kit):
    me = kit.name
    w = 'https://a.x'
    R = [{'kind': 'join', 'data': {'name': me, 'url': w}}, {'kind': 'supply', 'data': {'shop': me, 'qty': 1, 'total': 1000, 'units': ['u1']}}, {'kind': 'settle', 'data': {'shop': w + '/', 'unit': 'u1', 'sku': 'S', 'amount': 2000}}, {'kind': 'settle', 'data': {'shop': 'https://b.x', 'unit': 'u9', 'amount': 5000}}, {'kind': 'expire', 'data': {'shop': me, 'cost': 500}}]
    o = run({'test_rows': R}, kit)
    assert o['sales'] == 1 and o['gross'] == 2000 and o['net_known'] == 770 and o['expired_cost'] == 500, o
    return True
