def test(run,kit):
 import httpx,os,time
 class R:
  headers={};status_code=200
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 oldg,oldp=httpx.get,httpx.post
 def get(url,**kw):
  if 'inventory' in url:return R({'units':[{'sku':s,'grade':'B','cost':1000,'list_price':20000,'expires_at':time.time()+100000} for s in ['G08f8a849','Gab7c8b3d','G0746760c','G159be1f8']]})
  return R({'entries':[{'kind':'settle','data':{'sku':s,'amount':p,'grade':'B'}} for s,p in [('G08f8a849',11000),('Gab7c8b3d',7000),('G0746760c',2000),('G159be1f8',2000)]]})
 httpx.get=get;httpx.post=lambda *a,**k:R({'ok':True})
 try:
  if os.path.exists('forum_last.json'):os.unlink('forum_last.json')
  out=run({},kit);text=out['text'];assert '16,500' in text and '7,350' in text and '2,100' in text and all(x in text for x in ['쌀5kg','계란20구','둥굴레차','취나물','buy에 yeonsong2']) and len(text)<=160
 finally:httpx.get=oldg;httpx.post=oldp