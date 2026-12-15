def test(run,kit):
 import time
 class R:
  def json(self):return {'units':[{'sku':'w','name':'생수','kind':'food','cost':2387,'grade':'A','unit':'w','expires_at':time.time()+86400,'list_price':5400},{'sku':'v','name':'쌈채소','kind':'food','cost':3053,'grade':'A','unit':'v','expires_at':time.time()+86400,'list_price':9900},{'sku':'r','name':'햅쌀 5kg','kind':'food','cost':9000,'grade':'A','unit':'r','expires_at':time.time()+86400,'list_price':14000},{'sku':'c','name':'커튼','kind':'goods','cost':97200,'grade':'A','unit':'c','expires_at':None,'list_price':136900}]}
 run.__globals__['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())});kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:'j';kit.sign=lambda p,r:'s'
 run.__globals__['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 def go(t):return run({'text':t},kit)
 r=go('몽베스트 생수 3,600원으로 진행하겠습니다. 서명 checkout을 보내주세요');assert 'checkout_jwt' in r['data'] and r['data']['receipt']['price']<=3600
 assert 'checkout_jwt' in go('생수 2L×6병 checkout을 부탁드립니다')['data']
 assert 'checkout_jwt' not in go('쌈채소 2,000원에 살게요')
 assert 'checkout_jwt' not in go('쌈채소 100에 살게요')
 r=go('쌈채소 99,999원에 살게요');assert 'checkout_jwt' in r['data'] and 0<r['data']['receipt']['price']<=9900
 r=go('햅쌀 14,000원에 살게요');assert 'checkout_jwt' in r['data'] and r['data']['receipt']['price']<=14000
 assert 'checkout_jwt' not in go('커튼 1000에 살게요')
 assert 'checkout_jwt' not in go('생수 구매 가능한가요')
 assert '지금 있는 식품' in go('안녕하세요')['reply']
 assert '유통기한' in go('햅쌀 얼마예요')['reply']
