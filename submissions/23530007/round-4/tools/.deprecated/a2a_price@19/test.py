def test(run, kit):
    r = run({}, kit)
    assert r['sku_ratio'] == 420, r
    assert r['rice_c'] and r['other_c'], r
    assert r['bc_h2'] == 2000, r
    assert r['bc_h1'] == 1000, r