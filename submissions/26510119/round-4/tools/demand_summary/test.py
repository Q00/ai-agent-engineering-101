def test(run, kit):
    res = run({'limit': 5}, kit)
    assert isinstance(res, dict)
    assert 'rows' in res
    assert len(res['rows']) <= 5
    return True
