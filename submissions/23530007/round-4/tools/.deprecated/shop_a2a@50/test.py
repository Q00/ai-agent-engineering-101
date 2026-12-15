def test(run, kit):
    o = run({'_pmt': 1}, kit)
    assert o, o
    o = run({'_memt': 1}, kit)
    assert o['held'] == (900, 900, True), o
    assert o['below_cost'] == 1000, o
    assert o['old'] == 1000, o