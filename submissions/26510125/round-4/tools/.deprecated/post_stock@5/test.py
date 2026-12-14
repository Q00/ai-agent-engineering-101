def test(run,kit):
 import httpx,os,time
 class R:
  headers={};status_code=200
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 oldg,oldp=httpx.get,httpx.post
 def get(url,**kw):
  if 'inventory' in url:return R({'units':[{'sku':'G11111111','name':'쌀','grade':'B','cost':1000,'list_price':10000,'expires_at':time.time()+100000}]})
  if 'ledger' in url:return R({'entries':[{'kind':'settle','data':{'item':'G11111111','amount':5000}}]})
  return R({})
 httpx.get=get;httpx.post=lambda *a,**k:R({'ok':True})
 try:
  if os.path.exists('forum_last.json'):os.unlink('forum_last.json')
  assert '4,500' in run({},kit)['text']
 finally:httpx.get=oldg;httpx.post=oldp
