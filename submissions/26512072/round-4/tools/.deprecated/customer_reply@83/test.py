def test(run,kit):
 import httpx,time,base64,json
 old=httpx.get
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'C','expires_at':time.time()+3600,'unit':'early','cert':{'sig':'unchanged'}},{'sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'C','expires_at':time.time()+90000,'unit':'late','cert':{'sig':'later'}}]}
 httpx.get=lambda *a,**kw:R()
 try:
  r=run({'text':'쌀 5kg 있어요?'},kit);assert isinstance(r['data']['checkout_jwt'],str)
  p=json.loads(base64.urlsafe_b64decode(r['data']['checkout_jwt'].split('.')[1]+'==='));assert p['task'] and p['cert']=={'sig':'unchanged'} and p['unit']=='early' and p['price']==10500
  r=run({'text':'정상 서명된 결제서 다시 발급','history':[{'text':'쌀 5kg 있어요?'},{'text':'새청무 [상품코드 G08f8a849]'}]},kit);assert isinstance(r['data']['checkout_jwt'],str)
  r=run({'text':'결제서 재발급'},kit);assert '상품명' in r['reply']
  assert run({'text':'환불해 주세요'},kit).get('defer')
 finally:httpx.get=old