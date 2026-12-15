def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'sku':'x','name':'상품','grade':'B','expires_at':123},{'sku':'y'}]}
 httpx.get=lambda *a,**k:R()
 try:
  out=run({'skus':['x']},kit); assert len(out['units'])==1 and out['units'][0]['grade']=='B'
 finally: httpx.get=old
