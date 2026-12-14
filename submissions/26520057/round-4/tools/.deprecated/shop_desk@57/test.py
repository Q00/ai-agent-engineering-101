def test(run, kit):
 import httpx,time,json
 now=time.time();U=[{'unit':'u-t1','sku':'G1f5bc355','name':'당일수확 GAP인증 쌈채소 모듬 4종 1kg','grade':'A','cost':5000,'expires_at':now+40*3600,'cert':'c1'},{'unit':'u-t2','sku':'G1f5bc355','name':'당일수확 GAP인증 쌈채소 모듬 4종 1kg','grade':'B','cost':5000,'expires_at':now+40*3600,'cert':'c2'},{'unit':'u-t3','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'B','cost':6000,'expires_at':now+60*3600,'cert':'c3'}]
 class R:
  def __init__(s,d):s.d=d
  def json(s):return s.d
 def g(url,**k):return R({'units':U}) if 'inventory' in url else R({'items':[{'sku':'G1f5bc355','list_price':9900},{'sku':'Gab7c8b3d','list_price':12900}]})
 old=httpx.get;httpx.get=g
 class K:
  market='http://fake';shop_url='http://fake-shop'
  def token(s,w):return 't'
  def sign_jwt(s,d,w):return json.dumps(d)
 try:
  a=run({'text':'쌈채소와 계란 있나요?','claimed_from':'a'},K());assert len(a['data']['checkout_jwts'])==2
  b=run({'text':'쌈채소 한 개 주세요','claimed_from':'b'},K());assert b['data']['checkout_jwts'][0]
 finally:httpx.get=old
