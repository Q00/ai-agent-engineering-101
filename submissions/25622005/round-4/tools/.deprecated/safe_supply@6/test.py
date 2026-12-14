def test(run,kit):
 import httpx,time,json
 from unittest.mock import patch
 class R:
  def __init__(self,x,status=200): self.x=x; self.status_code=status; self.headers={}; self.is_success=status<400
  def json(self): return self.x
  def raise_for_status(self): assert self.is_success
 def req(method,url,headers=None,**kw):
  if url.endswith('/api/inventory'): return R({'units':[]})
  if url.endswith('/api/catalog'): return R([{'sku':'G08f8a849','list_price':20900,'shelf_hours':200}])
  if url.endswith('/api/shops'): return R([])
  if '/api/ledger?' in url: return R([])
  if url.endswith('/api/supply') and 'sku' in kw['json']: return R({'units':[{'grade':'C'},{'grade':'B'}], 'total':20000,'quote':'q','pay':{'to':'0x123','wei':'1'}},402)
  if url.endswith('/api/supply'): return R({'ok':True})
  raise AssertionError(url)
 with patch.object(httpx,'request',req):
  result=run({'skus':['G08f8a849']},kit)
 assert result.get('spent')==20000,result
 assert result['results'][0]['qty']==2
 assert run({},kit).get('error')=='invalid sku'
