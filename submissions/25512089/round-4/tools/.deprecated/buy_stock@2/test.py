def test(run, kit):
    x=run({'sku':'G08f8a849','qty':1,'max_cost':9000,'target_price':10620,'grade':'B','min_profit':500,'quote_only':True},kit)
    assert isinstance(x,dict) and x.get('bought') is False
    y=run({'sku':'x','qty':0,'max_cost':1,'target_price':1,'grade':'B'},kit)
    assert y['bought'] is False
