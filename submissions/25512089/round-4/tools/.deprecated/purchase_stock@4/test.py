def test(run,kit):
 r=run({'skus':['G08f8a849'],'qty':1},kit); assert r['status']==402 and r['mode']=='quote'
 r=run({'skus':['G08f8a849','G159be1f8'],'qty':1},kit); assert r['error']=='one_sku_required'
 r=run({'skus':['G08f8a849'],'qty':1,'live':True,'expected_sale_price':20000},kit); assert r['error']=='owner_authorization_required'
