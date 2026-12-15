def test(run, kit):
    r = run({'q': 'zzz_none'}, kit)
    assert isinstance(r, dict)
    r = run({'file': '../x'}, kit)
    assert 'error' in r
