def test(run, kit):
    x=run({'sku':'G00a44d3b','qty':1,'max_cost':100000,'target_price':200000}, kit)
    assert isinstance(x,dict)
