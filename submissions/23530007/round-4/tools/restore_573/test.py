def test(run, kit):
    o = run({'apply': False}, kit)
    assert o['ok'], o
