def test(run,kit):
 import time
 class R:
  def json(s):return {'units':[{'sku':'g','name':'생수','kind':'food','cost':2387,'grade':'A','unit':'g','expires_at':time.time()+86400,'supplied_at':time.time()-3600,'list_price':5400}]}
 run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())})
 kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s'
 run.__globals__['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 ok=run({'text':'생수 살게요','history':[]},kit);no=run({'text':'생수 100에 살게요','history':[]},kit)
 assert ok.get('state')=='completed' and list(ok['data'])==['checkout_jwt'] and not no.get('data')
