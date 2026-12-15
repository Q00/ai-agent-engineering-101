def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return []
 class C:
  def __init__(self,*a,**k): pass
  def __enter__(self): return self
  def __exit__(self,*a): pass
  def get(self,*a,**k): return R()
 class K:
  market='https://market.ourolabs.ai'
  shop_url='https://shop.example'
  def token(self,role): return 'test-token'
 old=httpx.Client; httpx.Client=C
 try:
  result=run({},K())
  assert result.get('pending')=={} or result.get('error')=='가게 URL 기록 없음'
 finally: httpx.Client=old
