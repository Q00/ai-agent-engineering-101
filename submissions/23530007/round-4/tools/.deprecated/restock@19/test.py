def test(run, kit):
    r = run({'_aug': {'plan': [{'sku': 'Gab7c8b3d', 'qty': 3}], 'have': {}}}, kit)
    assert 'aug' in r, r
    assert r['aug'][0]['qty'] >= 3 and r['aug'][0]['fast']