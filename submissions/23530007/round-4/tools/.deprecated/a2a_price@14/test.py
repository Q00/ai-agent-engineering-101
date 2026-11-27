def test(run, kit):
    r = run({}, kit)
    assert r['capAB'] == 4800 and r['capC'] == 900 and r['none'] is None, r
    assert r['egg_locked'] >= 8450 * 1.05, r
    return r
