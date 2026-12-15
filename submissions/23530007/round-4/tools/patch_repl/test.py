def test(run, kit):
    r = run({'apply': True}, kit)
    assert r.get('ok'), r
    assert not r.get('applied'), r
