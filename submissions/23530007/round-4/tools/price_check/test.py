def test(run, kit):
    r = run({'sku': 'GX'}, kit)
    assert r['units'] and r['units'][0]['p0'] > 0, r
