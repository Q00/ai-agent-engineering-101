def test(run, kit):
    r = run({'q': ['version']}, kit)
    assert isinstance(r, dict)
    assert 'ok' in r
