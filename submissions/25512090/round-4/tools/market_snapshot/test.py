def test(run, kit):
    res = run({}, kit)
    assert isinstance(res, dict)
    for k in ['catalog', 'demand', 'restock', 'surge']:
        assert k in res
    return True
