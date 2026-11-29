def test(run, kit):
    res = run({'path': 'ROUND4.md'}, kit)
    assert isinstance(res, dict)
    assert 'status' in res
    assert 'body' in res
    return True
