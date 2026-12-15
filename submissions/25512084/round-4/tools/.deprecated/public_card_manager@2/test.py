def test(run,kit):
 import httpx,time
 old=httpx.get
 class R:
  status_code=200
  def raise_for_status(self):pass
  def json(self):return {'items':[{'sku':'G159be1f8','name':'취나물','grade':'C','expires_at':time.time()+3000}]}
 httpx.get=lambda *a,**k:R()
 try:
  x=run({'mode':'write'},kit);assert '취나물 2,100크레딧' in x['card']['description'];assert len(x['card']['skills'])==3
  assert run({'mode':'write'},kit)['written']==False
  assert run({'mode':'bad'},kit)['error']=='invalid mode'
 finally:httpx.get=old
