def test(run, kit):
    r = run({'_pmt': 1}, kit)
    assert r[1][0] < 1000 and r[2][0] < 1000 and r[2][1] < 1000, r