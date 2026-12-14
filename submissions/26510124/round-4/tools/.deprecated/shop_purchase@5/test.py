def test(run,kit):
 r=run({'request_id':'x','sku':'s','qty':1,'_shop_policy':{}},kit)
 assert r['status']=='rejected' and r['reason']=='workflow'
