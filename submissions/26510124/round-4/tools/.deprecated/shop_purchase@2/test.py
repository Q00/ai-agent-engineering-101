def test(run,kit):
 r=run({'request_id':'x','sku':'s','qty':1},kit)
 assert isinstance(r,dict) and 'status' in r
