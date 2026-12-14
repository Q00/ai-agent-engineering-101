def test(run, kit):
    assert callable(run)
    r=run({'sku':'x','want':0,'tries':0,'max_cost':{},'inventory_limit':80,'sku_limit':5},kit)
    assert isinstance(r,dict)
    return True
