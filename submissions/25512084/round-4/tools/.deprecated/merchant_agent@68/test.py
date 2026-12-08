import time
def test(run,kit):
 m=run.__globals__['_m']();old=m.httpx.Client;oldlog=m.log;m.log=lambda x:None
 class R:
  def __init__(s,x):s.x=x
  def json(s):return s.x
 class C:
  def __init__(s,**k):pass
  def __enter__(s):return s
  def __exit__(s,*a):pass
  def get(s,url,**k):
   units=[{'sku':'G3c4127d8','unit':'a','name':'백미 쌀 2kg','grade':'C','cost':1000,'list_price':4200,'expires_at':time.time()+50000},{'sku':'G2b27288a','unit':'b','name':'현미 쌀 2kg','grade':'B','cost':1000,'list_price':8000,'expires_at':time.time()+100000}]
   return R({'units':units} if 'inventory' in url else {'items':units})
 class K:
  market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
  def token(s,r):return 't'
  def sign_jwt(s,p,r):return 'signed'
 try:
  m.httpx.Client=C;k=K()
  for q in ['현미 2kg 구매하고 싶습니다 결제서 주세요','현미 2kg 사려고 합니다. 결제서를 보내 주세요. 확인하고 결제하겠습니다','현미 2kg 서명된 결제서를 보내주세요. 결제서 확인하고 결정하겠습니다']:
   r=run({'text':q,'task_id':'t'},k);assert r['data']['item']=='G2b27288a',r
  for q in ['현미 2kg 재고 가격 알려주세요','현미 2kg 가격이 괜찮으면 결제서 주세요','새청무 14,150크레딧 구매할게요 결제서 주세요','현미 B등급 9000크레딧 결제서 주세요']:
   r=run({'text':q,'task_id':'t'},k);assert 'data' not in r
  for q in ['현미 백미 둘 다 구매할게요','생수와 둥굴레차 재고 있나요?']:
   r=run({'text':q,'task_id':'t'},k);assert 'data' not in r and r['state']=='input_required' and '상품별' in r['reply']
  r=run({'text':'총각김치 말고 배추김치 구매할게요 결제서 주세요','task_id':'t'},k);assert 'data' not in r and '다시' in r['reply']
  r=run({'text':'계란이랑 과자 찾습니다. C등급이나 소비기한 하루 정도 남은 건 안 살게요. 결제서 부탁드립니다.','task_id':'t'},k);assert 'data' not in r and '등급 제외' in r['reply']
 finally:m.httpx.Client=old;m.log=oldlog
