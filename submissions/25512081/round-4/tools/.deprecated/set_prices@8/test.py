def test(run, kit):
    r = run({'median': {'test_sku': 1000}}, kit)
    assert r['ok'] and r['prices']['median'].get('test_sku') == 1000
    r2 = run({'median': {'test_sku': None}}, kit)
    assert 'test_sku' not in r2['prices']['median']
    return True
