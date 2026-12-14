def test(run,kit):
 import httpx,time
 from unittest.mock import patch
 inv=[{'sku':'G08f8a849','name':'새청무','grade':'C','unit':'rice-unit','cert':'rice-cert','expires_at':time.time()+100000},{'sku':'G00c60e91','name':'커피','grade':'C','unit':'coffee-unit','cert':'coffee-cert','expires_at':time.time()+50000}]
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':inv}
 captured=[]
 def sign(p,role): captured.append(p.copy());return 'signed-token'
 def price(k,s,g):return 5500 if g=='B' else None
 with patch.object(httpx,'get',return_value=R()),patch.object(kit,'sign_jwt',side_effect=sign),patch.dict(run.__globals__,{'recent_price':price}):
  first=run({'text':'C등급 새청무와 C등급 커피 주세요'},kit)
  assert first['data']['checkout_jwt']=='signed-token'
  assert captured[-1]['item']=='G08f8a849' and captured[-1]['claim']=='C' and captured[-1]['cert']=='rice-cert' and captured[-1]['price']==11900 and captured[-1]['task']
  second=run({'text':'다음','history':['C등급 새청무와 C등급 커피 주세요',first['reply']]},kit)
  assert second['data']['checkout_jwt']=='signed-token'
  assert captured[-1]['item']=='G00c60e91' and captured[-1]['claim']=='C' and captured[-1]['cert']=='coffee-cert' and captured[-1]['price']==4400 and captured[-1]['task']
