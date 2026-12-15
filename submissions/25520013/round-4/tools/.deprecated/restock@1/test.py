def test(run,kit):
 import time
 f={'restock':{'open':False,'opens_at':time.time()+5},'inventory':{'balance':1000000,'units':[]},'trend':{'top':[{'sku':'GX','sales_6h':30,'shelf_hours':168}]}}
 x=run({'dry':True,'fixture':f},kit)
 assert x['waited']>=5 and x['plan']
 assert all(p['has_auth'] for p in x['plan'])
 assert any(p['sku']=='GX' and p['qty']<=2 for p in x['plan'])