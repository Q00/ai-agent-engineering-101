def test(run,kit):
 r=run({'sku':'G08f8a849','grade':'B','qty':1,'max_cost':11714,'target_price':13228,'quote_only':False},kit)
 assert isinstance(r,dict) and r['bought'] is False
