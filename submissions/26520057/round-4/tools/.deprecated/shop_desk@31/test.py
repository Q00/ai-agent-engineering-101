def test(run,kit):
 import httpx,json,time
 now=time.time();U=[{'unit':'u-t1','sku':'G1f5bc355','name':'당일수확 GAP인증 쌈채소 모듬 4종 1kg','grade':'A','cost':5000,'expires_at':now+40*3600,'cert':'c1'},{'unit':'u-t2','sku':'G1f5bc355','name':'당일수확 GAP인증 쌈채소 모듬 4종 1kg','grade':'B','cost':5000,'expires_at':now+40*3600,'cert':'c2'},{'unit':'u-t3','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'B','cost':6000,'expires_at':now+60*3600,'cert':'c3'}]
 class R:
  def __init__(s,d):s.d=d
  def json(s):return s.d
 def g(url,**k):return R({'units':U} if 'inventory' in url else {'items':[{'sku':'G1f5bc355','list_price':9900},{'sku':'Gab7c8b3d','list_price':12900}]})
 class K:
  market='http://fake';shop_url='http://fake-shop'
  def token(s,w):return 't'
  def sign_jwt(s,d,w):return json.dumps(d)
 old=httpx.get;httpx.get=g
 try:
  a=run({'text':'쌈채소와 계란 있나요?','claimed_from':'테스트-a001'},K());j=[json.loads(x) for x in a['data']['checkout_jwts']];assert {x['item'] for x in j}=={'G1f5bc355','Gab7c8b3d'}
  b=run({'text':'쌈채소 한 개 주세요','claimed_from':'테스트-b002'},K());assert json.loads(b['data']['checkout_jwts'][0])['unit'] not in {x['unit'] for x in j}
 finally:httpx.get=old
