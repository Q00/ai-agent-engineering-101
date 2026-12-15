def test(run, kit):
    res = run({'role': 'buyer', 'limit': 5}, kit)
    assert isinstance(res, dict)
    assert ('posts' in res) or ('error' in res)
    bad = run({'role': 'xx'}, kit)
    assert 'error' in bad
    return True
