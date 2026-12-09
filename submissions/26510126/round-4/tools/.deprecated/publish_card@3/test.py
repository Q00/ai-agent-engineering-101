def test(run, kit):
    r = run({}, kit)
    assert r['published'] is True
    assert 'sku_count' in r
