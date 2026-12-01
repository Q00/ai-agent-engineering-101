def test(run,kit):
 import sys,types
 events=[]
 class R:
  def __init__(self,b): self.status_code=200; self.is_success=True; self.b=b
  def json(self): return self.b
 http=types.ModuleType('httpx')
 http.get=lambda url,**kw:(events.append(url) or R({'x':1}))
 sys.modules['httpx']=http
 shop=types.ModuleType('shop'); shop.__path__=[]; ass=types.ModuleType('shop.assortment')
 ass.assortment_plan=lambda **kw:(assert_keys(kw) or [{'sku':'X'}])
 def assert_keys(x):
  assert set(x)=={'catalog','shops','ledger','posts','own_shop','now'}
  assert x['own_shop']=='testshop'
 sys.modules['shop']=shop; sys.modules['shop.assortment']=ass
 class K:
  market='https://market.ourolabs.ai'; name='testshop'
  def token(self,r): return 't'
 out=run({'op':'assortment'},K())
 assert out['ok'] and out['candidates']==[{'sku':'X'}] and len(events)==4
