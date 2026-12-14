def test(run,kit):
 import httpx,time,os,json
 from unittest.mock import patch
 now=time.time()
 class R:
  def __init__(self,x): self.x=x
  def raise_for_status(self): pass
  def json(self): return self.x
 def get(url,headers=None,params=None,timeout=None):
  if url.endswith('/api/inventory'): return R({'units':[{'unit':'u1','sku':'s','name':'쌀','grade':'B','cost':10000,'supplied_at':now-5*3600,'expires_at':now+20000}]})
  if url.endswith('/api/catalog'): return R([{'sku':'s','list_price':20000,'shelf_hours':100}])
  if url.endswith('/api/shops'): return R([{'url':'other'+str(i),'stock':{'s':1}} for i in range(6)])
  if url.endswith('/api/ledger'): return R([{'seq':1,'ts':now-100,'kind':'settle','data':{'sku':'s','grade':'B','amount':19000}}] if params['after']==0 else [])
  raise AssertionError(url)
 with patch.object(httpx,'get',get):
  result=run({},kit)
 assert result.get('ok'),result
 with open('prices.json',encoding='utf8') as f: rows=json.load(f)
 assert rows[0]['가격']==19000 and rows[0]['하한']==10829 and rows[0]['정가판매']
