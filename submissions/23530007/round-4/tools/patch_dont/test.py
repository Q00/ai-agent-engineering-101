def test(run, kit):
    r = run({'apply': True}, kit)
    assert r.get('ok') is True, r