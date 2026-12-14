def test(run, kit):
    r = run({'override': {'TEST_SKU': 1000}, 'median': {'TEST_SKU': 1200}}, kit)
    assert r['ok'] is True
    assert r['prices']['override']['TEST_SKU'] == 1000
    assert r['prices']['median']['TEST_SKU'] == 1200
    r2 = run({'override': {'TEST_SKU': None}, 'median': {'TEST_SKU': None}}, kit)
    assert 'TEST_SKU' not in r2['prices']['override']
    assert 'TEST_SKU' not in r2['prices']['median']
    return True
