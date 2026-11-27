def test(run, kit):
    r = run({}, kit)
    assert r['clear'] is True and r['price'] > 0, r
    assert r['capAB'] == 4800 and r['capC'] == 900 and r['none'] is None, r