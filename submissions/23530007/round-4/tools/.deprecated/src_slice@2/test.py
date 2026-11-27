def test(run, kit):
    r = run({'name': 'src_slice', 'start': 0, 'n': 20}, kit)
    assert r['len'] > 0
