def test(run, kit):
    r=run({},kit)
    assert r['ok'] is True
    assert r['skus'] >= 0
