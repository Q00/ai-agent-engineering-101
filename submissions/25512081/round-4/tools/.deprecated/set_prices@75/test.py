def test(run, kit):
    r = run({'median': {'TEST_SKU': 100}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['dry'] is True
    assert r['prices']['median']['TEST_SKU'] == 100
    r2 = run({'override': {'TEST_SKU': 90}, 'dry': True}, kit)
    assert r2['prices']['override']['TEST_SKU'] == 90
    r3 = run({'median': {'TEST_SKU': None}, 'dry': True}, kit)
    assert 'TEST_SKU' not in r3['prices']['median']
    return True
