def test(run,kit):
 import httpx,json
 orig_get=httpx.get; orig_post=httpx.post
 class R:
  def __init__(self,code,data): self.status_code=code; self._d=data; self.text=json.dumps(data)
  def raise_for_status(self):
   if self.status_code>=400: raise Exception('http')
  def json(self): return self._d
 calls=[]
 def fget(url,headers=None,timeout=20):
  if '/api/inventory' in url: return R(200,{'units':[]})
  if '/api/catalog' in url: return R(200,{'items':[{'sku':'S1','name':'우유 500ml','category':'식품>우유','cost_price':2000,'list_price':5000}]})
  if '/api/forum' in url: return R(200,[])
  return R(200,{})
 def fpost(url,headers=None,json=None,timeout=30):
  calls.append(json)
  if 'tx_hash' in (json or {}):
   assert json.get('quote')=='q-1'
   return R(200,{'total':4000,'units':[{'unit':'u1'},{'unit':'u2'}]})
  return R(402,{'quote':'q-1','total':4000,'pay':{'to':'0x1234','wei':4000,'data':'0x01'}})
 httpx.get=fget; httpx.post=fpost
 try:
  out=run({'skus':['S1']},kit)
  assert out['results'][0]['bought']==2, out
  assert any('tx_hash' in c for c in calls), calls
 finally:
  httpx.get=orig_get; httpx.post=orig_post
