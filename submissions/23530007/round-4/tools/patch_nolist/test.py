def test(run, kit):
    r = run({'apply': True}, kit)
    assert r.get('applied') is not True
    assert 'ok' in r