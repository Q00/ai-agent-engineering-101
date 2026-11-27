def test(run, kit):
    r = run({'apply': True}, kit)
    assert r['written'] is False
    assert r['new_ok'] or r['already'], r
