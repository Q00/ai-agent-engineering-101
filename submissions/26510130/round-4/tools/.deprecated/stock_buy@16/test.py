def test(run,kit):
 assert run({},kit)['error']=='SKU 필요'
 g=run.__globals__; original=g['_one']; calls=[]
 try:
  def fake(sku,args,kit):
   calls.append(sku); return {'sku':sku,'status':200,'paid_total':2}
  g['_one']=fake
  r=run({'skus':['x','y'],'max_total':10,'fresh_budget':10},kit)
  assert calls==['x','y'] and r['skus']==['x','y']
 finally:g['_one']=original
