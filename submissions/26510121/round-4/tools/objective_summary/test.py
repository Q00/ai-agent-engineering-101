def test(run,kit):
 g=run.__globals__; old=g['httpx'].get
 class R:
  status_code=200
  def json(self): return {'shops':[{'name':'test','rank':2}]}
 class K: market='https://market.ourolabs.ai'; name='test'
 try:
  g['httpx'].get=lambda *a,**k:R()
  assert run({},K())['our_rank']['rank']==2
 finally: g['httpx'].get=old