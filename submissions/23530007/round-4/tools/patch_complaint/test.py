def test(run, kit):
    r = run({'apply': True}, kit)
    assert r.get('ok') or 'missing' in r, r
    assert not r.get('applied'), r
