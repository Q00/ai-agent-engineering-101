def test(run, kit):
    assert kit.testing is True
    r = run({'median': {'test_sku_a': 12300}}, kit)
    assert r.get('ok') is True
    assert r['prices'].get('median', {}).get('test_sku_a') == 12300
    r2 = run({'median': {'test_sku_a': None}}, kit)
    assert 'test_sku_a' not in r2['prices'].get('median', {})
    return True
