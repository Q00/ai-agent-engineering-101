def test(run,kit):
 import httpx,time
 from unittest.mock import patch
 now=time.time()
 inv=[{'sku':'G08f8a849','name':'새청무','grade':'C','unit':'long','cert':'long-cert','expires_at':now+700000},{'sku':'G08f8a849','name':'새청무','grade':'C','unit':'short','cert':'short-cert','expires_at':now+50000},{'sku':'G00c60e91','name':'커피','grade':'C','unit':'coffee-unit','cert':'coffee-cert','expires_at':now+50000}]
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':inv}
 captured=[]
 def sign(p,role): captured.append(p.copy());return 'signed-token'
 def price(k,s,g):return 5500 if g=='B' else None
 with patch.object(httpx,'get',return_value=R()),patch.object(kit,'sign_jwt',side_effect=sign),patch.dict(run.__globals__,{'recent_price':price}):
  first=run({'text':'C등급 새청무와 C등급 커피 주세요'},kit)
  assert first['data']['checkout_jwt']=='signed-token'
  p=captured[-1];assert p['item']=='G08f8a849' and p['unit']=='short' and p['claim']=='C' and p['cert']=='short-cert' and p['price']==10500 and p['task']
  second=run({'text':'다음','history':['C등급 새청무와 C등급 커피 주세요',first['reply']]},kit)
  p=captured[-1];assert second['data']['checkout_jwt']=='signed-token' and p['item']=='G00c60e91' and p['cert']=='coffee-cert' and p['price']==4400 and p['task']
  inv.pop(1)
  run({'text':'C등급 새청무'},kit)
  assert captured[-1]['unit']=='long' and captured[-1]['price']==11900
