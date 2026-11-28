def test(run, kit):
    r = run({'q': ['version'], 'leaf': True}, kit)
    assert isinstance(r, dict)
    assert 'ok' in r
