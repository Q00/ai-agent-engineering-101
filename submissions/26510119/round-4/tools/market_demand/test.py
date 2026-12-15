def test(run, kit):
    res = run({}, kit)
    assert isinstance(res, dict)
    assert 'demand' in res
    assert 'supply_prices' in res
    return True
