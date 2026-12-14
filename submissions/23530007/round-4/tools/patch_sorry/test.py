def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('applied') is False or r.get('ok') is False, r
