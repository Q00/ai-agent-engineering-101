def test(run, kit):
    r = run({}, kit)
    assert r['A20'] is False and r['A5'] is True and r['A7'] is False and r['goods'] is False, r