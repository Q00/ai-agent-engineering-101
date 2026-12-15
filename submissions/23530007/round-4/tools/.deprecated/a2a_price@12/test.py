def test(run, kit):
    r = run({}, kit)
    assert r['price'] == 1800, r
    assert r['clear'] is True