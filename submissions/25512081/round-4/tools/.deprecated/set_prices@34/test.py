def test(run, kit):
    r = run({'override': {'x_sku': 1234}, 'median': {'x_sku': 1300}, 'dry': True}, kit)
    assert r.get('ok') is True
    assert r['prices']['override']['x_sku'] == 1234
    assert r['prices']['median']['x_sku'] == 1300
    r2 = run({'override': {'x_sku': None}, 'dry': True}, kit)
    assert 'x_sku' not in r2['prices'].get('override', {})
    return True
