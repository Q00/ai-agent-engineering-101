def test(run, kit):
    r = run({'override': {'TEST_SKU': 5}, 'median': {'TEST_SKU': 9}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['dry'] is True
    assert r['prices']['override']['TEST_SKU'] == 5
    assert r['prices']['median']['TEST_SKU'] == 9
    r2 = run({'median': {'TEST_SKU': None}, 'dry': True}, kit)
    assert 'TEST_SKU' not in r2['prices']['median']
    return True
