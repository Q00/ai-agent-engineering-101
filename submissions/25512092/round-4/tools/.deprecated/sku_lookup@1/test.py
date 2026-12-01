def test(run, kit):
    inv = {'units': [{'unit': 'u-1', 'sku': 'Ga7322f13', 'name': '3초 떡볶이', 'category': 'a>b', 'list_price': 100, 'grade': 'A', 'expires_at': 1}, {'unit': 'u-2', 'sku': 'X', 'name': 'x', 'list_price': 1}]}
    res = run({'skus': ['Ga7322f13'], '_inventory': inv}, kit)
    assert res['ok'] is True
    assert res['count'] == 1
    assert res['units'][0]['unit'] == 'u-1'
    return True
