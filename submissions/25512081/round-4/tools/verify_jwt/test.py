def test(run, kit):
    r = run({'jwt': 'a.b.c'}, kit)
    assert r['status'] == 'bad', r
    r2 = run({'jwt': ''}, kit)
    assert r2['status'] == 'bad', r2
