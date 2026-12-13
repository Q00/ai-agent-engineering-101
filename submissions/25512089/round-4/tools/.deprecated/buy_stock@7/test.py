def test(run,kit):
 b={'sku':'G08f8a849','grade':'B','qty':1,'max_cost':11714,'target_price':13228,'min_profit':1172,'quote_only':False}
 r=run(b,kit); assert isinstance(r,dict) and r.get('bought') is False
 r=run(dict(b,grade='A'),kit); assert r.get('bought') is False
 r=run(dict(b,quote_only='no'),kit); assert r.get('bought') is False
