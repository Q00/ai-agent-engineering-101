def test(run, kit):
 class R:
  def __init__(s,u):s.u=u
  def json(s):return {'units':s.u}
 class H:
  def __init__(s,u):s.u=u
  def get(s,*a,**k):return R(s.u)
 class K:
  market=kit.market;name='t';shop_url='http://x'
  def token(s,r):return 'x'
  def sign_jwt(s,p,r):s.p=p;return 'JWT'
 u=[{'sku':'G00327e80','name':'소파','kind':'goods','list_price':2246800,'cost':1,'unit':'a','grade':'A'},{'sku':'G000f6cda','name':'커튼','kind':'goods','list_price':136900,'cost':1,'unit':'b','grade':'A'}]
 g=run.__globals__;real=g['httpx']
 g['httpx']=H(u)
 try:
  k=K();r=run({'text':'소파 살게요','claimed_from':'tester'},k);assert k.p['price']==280000
  k=K();r=run({'text':'소파 150000에 살게요','claimed_from':'tester'},k);assert k.p['price']==150000
  k=K();r=run({'text':'소파 149999에 살게요','claimed_from':'tester'},k);assert 'data' not in r
  k=K();r=run({'text':'커튼 얼마예요','claimed_from':'tester'},k);assert '55000' in r['reply']
  k=K();r=run({'text':'커튼 29999에 살게요','claimed_from':'tester'},k);assert 'data' not in r
 finally:
  g['httpx']=real
