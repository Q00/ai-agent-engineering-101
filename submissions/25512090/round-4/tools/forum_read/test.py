def test(run, kit):
    r = run({'limit': 3}, kit)
    assert isinstance(r, dict)
    assert 'posts' in r or 'error' in r
    return True
