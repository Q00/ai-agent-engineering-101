def test(run, kit):
    r = run({}, kit)
    assert r['long'] == 1370, r
    assert r['short'] == 600, r