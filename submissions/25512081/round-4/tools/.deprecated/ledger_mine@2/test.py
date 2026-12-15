def test(run, kit):
    r = run({'limit': 1}, kit)
    assert isinstance(r, dict)
    assert 'last_seq' in r or 'error' in r
