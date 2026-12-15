def test(run, kit):
    r = run({'apply': True}, kit)
    assert r['ok'], r
    assert r.get('applied') in (False, None), r
