def test(run, kit):
    fx = [{'unit': 'u1', 'sku': 'G00c60e91', 'name': '커피', 'kind': 'food', 'cost': 4618, 'list_price': 9900, 'grade': 'C', 'expires_at': 1, 'supplied_at': 1}, {'unit': 'u3', 'sku': 'G00c60e91', 'grade': 'B', 'expires_at': 9e9}, {'unit': 'u4', 'sku': 'G00c60e91', 'grade': 'expired', 'expires_at': 9e9}, {'unit': 'u2', 'sku': 'X', 'grade': 'A'}]
    r = run({'sku': 'G00c60e91', 'test_units': fx}, kit)
    assert r['count'] == 1 and r['expired'] == 2, r
    assert r['units'][0]['grade'] == 'B'
    return True
