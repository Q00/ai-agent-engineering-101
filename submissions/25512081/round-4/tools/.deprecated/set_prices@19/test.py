def test(run, kit):
    r = run({'override': {}, 'median': {'test_sku_x': 1000}}, kit)
    assert r.get('ok') is True
    assert r['prices']['median'].get('test_sku_x') == 1000
    r2 = run({'median': {'test_sku_x': None}}, kit)
    assert 'test_sku_x' not in r2['prices']['median']
    return True
