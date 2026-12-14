def test(run, kit):
    r = run({'override': {'TEST_SKU': 1234}, 'median': {'TEST_SKU': 2000}, 'dry': True}, kit)
    assert r['ok'] is True and r['dry'] is True
    assert r['prices']['override']['TEST_SKU'] == 1234
    assert r['prices']['median']['TEST_SKU'] == 2000
    r2 = run({'override': {'TEST_SKU': None}, 'dry': True}, kit)
    assert 'TEST_SKU' not in r2['prices'].get('override', {})
    return True
