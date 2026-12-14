def test(run, kit):
    r = run({'text': 'test', 'data': {'sku': 'G0746760c'}}, kit)
    assert isinstance(r, dict)
    assert ('reply' in r) or (r.get('defer') is True)
    if 'data' in r:
        assert set(r['data'].keys()) >= {'checkout_jwt', 'item', 'price'}
    r2 = run({'text': '안녕하세요', 'data': {}}, kit)
    assert isinstance(r2, dict)
    return True
