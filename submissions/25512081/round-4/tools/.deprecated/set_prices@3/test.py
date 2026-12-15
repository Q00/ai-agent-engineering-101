def test(run, kit):
    r = run({'median': {'T_SKU': 1234}}, kit)
    assert r['median']['T_SKU'] == 1234
    r = run({'override': {'T_SKU': 999}}, kit)
    assert r['override']['T_SKU'] == 999
    r = run({'override': {'T_SKU': None}}, kit)
    assert 'T_SKU' not in r['override']
    r = run({'median': {'T_SKU': None}}, kit)
    assert 'T_SKU' not in r['median']
    return True
