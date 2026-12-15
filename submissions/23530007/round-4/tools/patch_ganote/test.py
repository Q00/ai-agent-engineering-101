def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('ok'), r
    assert r.get('applied') is False, r
