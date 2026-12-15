def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('ok') or r.get('status') == 'already', r
