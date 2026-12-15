def test(run,kit):
 import time
 class R:
  def json(self):return {'units':[{'sku':'v','name':'쌈채소','kind':'food','cost':3053,'grade':'A','unit':'v','expires_at':time.time()+86400,'list_price':9900},{'sku':'r','name':'햅쌀 상등급','kind':'food','cost':9000,'grade':'A','unit':'r','expires_at':time.time()+86400,'list_price':14000}]}
 run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s'
 run.__globals__['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 g=lambda t:run({'text':t,'history':['쌈채소 있나요']},kit)
 r=g('6,999원에 하겠습니다. 등급 C 확인해 주세요');assert 'checkout_jwt' in r['data'] and r['data']['receipt']['sku']=='v' and r['data']['receipt']['price']==6435
 assert 'checkout_jwt' not in g('쌈채소 100에 살게요')
 assert 'checkout_jwt' in g('쌈채소 살게요')['data']
