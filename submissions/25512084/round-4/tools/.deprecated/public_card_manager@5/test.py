def test(run,kit):
 import httpx,time
 old=httpx.get
 class R:
  status_code=200
  def raise_for_status(self):pass
  def json(self):return {'items':[{'sku':'x','name':'취나물','expires_at':time.time()+3000}]}
 httpx.get=lambda *a,**k:R()
 try:
  assert '취나물' in run({'mode':'write'},kit)['card']['description']
  assert run({'mode':'write'},kit)['written']==False
  assert run({'mode':'read'},kit)['status']==200
 finally:httpx.get=old