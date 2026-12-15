def test(run, kit):
    res = run({}, kit)
    assert isinstance(res, dict)
    assert 'ts' in res and 'restock' in res and 'surge' in res and 'demand_top' in res
    return True
