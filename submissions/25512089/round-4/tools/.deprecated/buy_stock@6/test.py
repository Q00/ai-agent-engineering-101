def test(run,kit):
    base={'sku':'G08f8a849','grade':'B','qty':1,'max_cost':11714,'target_price':13228,'min_profit':1172,'quote_only':False}
    r=run(base,kit)
    assert isinstance(r,dict) and r.get('bought') is False
    r=run(dict(base,grade='A'),kit)
    assert r.get('bought') is False
