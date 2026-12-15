def test(run,kit):
 import time
 class R:
  def json(self):return {'units':[{'sku':'e','name':'계란','kind':'food','cost':8536,'grade':'A','unit':'e','expires_at':time.time()+86400,'supplied_at':time.time()-72000,'list_price':12900}]}
 run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())})
 kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s'
 run.__globals__['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 ok=run({'text':'계란 9,697원에 살게요','history':[]},kit)
 no=run({'text':'계란 9,000원에 살게요','history':[]},kit)
 assert ok.get('state')=='completed' and 'data' in ok, ok
 assert 'data' not in no, no
