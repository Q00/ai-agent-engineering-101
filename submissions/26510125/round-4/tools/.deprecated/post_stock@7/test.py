def test(run,kit):
 import httpx,os,time
 class R:
  headers={};status_code=200
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 oldg,oldp=httpx.get,httpx.post
 def get(url,**kw):
  if 'inventory' in url:return R({'units':[{'sku':s,'name':n,'grade':'B','cost':1000,'list_price':10000,'expires_at':time.time()+100000} for s,n in [('G08f8a849','쌀'),('Gab7c8b3d','계란'),('G0746760c','차'),('G159be1f8','나물')]]})
  if 'ledger' in url:return R({'entries':[{'kind':'settle','data':{'item':'G08f8a849','amount':5000}}]})
  return R({})
 httpx.get=get;httpx.post=lambda *a,**k:R({'ok':True})
 try:
  if os.path.exists('forum_last.json'):os.unlink('forum_last.json')
  out=run({},kit);text=out['text'];assert '4,500' in text and all(x in text for x in ['쌀5kg','계란20구','둥굴레차','취나물','buy에 yeonsong2']) and len(text)<=160
 finally:httpx.get=oldg;httpx.post=oldp
