def test(run,kit):
    assert run({'file':'not-allowed','offset':0,'limit':10},kit)['reason']=='path_or_range_not_allowed'
    assert run({'file':'tools/safe_supply_one/logic.py','offset':-1,'limit':1},kit)['reason']=='path_or_range_not_allowed'
    assert run({'file':'tools/safe_supply_one/logic.py','offset':0,'limit':4001},kit)['reason']=='path_or_range_not_allowed'
    assert run({'file':'tools/safe_supply_one/logic.py','offset':0,'limit':0},kit)['reason']=='path_or_range_not_allowed'
