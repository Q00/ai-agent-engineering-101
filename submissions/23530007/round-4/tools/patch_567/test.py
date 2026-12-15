def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('ok') or r.get('already'), r
    assert not r.get('written')
