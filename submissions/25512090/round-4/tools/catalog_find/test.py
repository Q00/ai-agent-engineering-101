def test(run, kit):
    res = run({'name_contains': '주스', 'want': 3}, kit)
    assert isinstance(res, dict)
    assert 'hits' in res and 'count' in res
    return True
