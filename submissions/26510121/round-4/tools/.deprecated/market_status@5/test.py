def test(run,kit):
 g=run.__globals__; http=g['httpx']; old=http.get
 class R:
  status_code=200; is_success=True
  def json(self): return {'units':[{'sku':'a','grade':'A','expires_at':123} for _ in range(7)]}
 class K:
  market='https://market.ourolabs.ai'; name='shop'
  def token(self,role): return 'test'
  def address(self,role): return '0x123'
 try:
  http.get=lambda *a,**kw:R()
  x=run({'paths':['/api/inventory'],'compact':True},K()); item=x['results'][0]
  assert item['status']==200 and item['body']['total']==7 and item['body']['skus'][0]['quantity']==7 and item['body']['skus'][0]['grades']=={'A':7} and isinstance(item['observed_at'],int)
  assert len(run({'paths':['/api/inventory']},K())['results'][0]['body']['units'])==7
 finally: http.get=old
