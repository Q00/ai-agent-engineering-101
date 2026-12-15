def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('status') == 'already' or r.get('ok') is True, r
    assert not r.get('written'), r
