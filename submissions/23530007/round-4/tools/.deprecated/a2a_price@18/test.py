def test(run, kit):
    r = run({}, kit)
    assert r['sku_ratio'] == 420, r
    assert r['rice_c'] and r['other_c'], r
