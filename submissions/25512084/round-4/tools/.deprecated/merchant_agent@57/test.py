def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda x:None
 ex=int(time.time()+20*3600);ex2=int(time.time()+40*3600)
 class R:
  def __init__(s,x):s.x=x
  def json(s):return s.x
 class C:
  def __init__(s,**k):pass
  def __enter__(s):return s
  def __exit__(s,*a):pass
  def get(s,url,**k):
   if 'inventory' in url:return R({'units':[{'sku':'G159be1f8','unit':'u','grade':'C','cert':{'grade':None},'cost':1629,'list_price':3950,'expires_at':ex},{'sku':'G3c4127d8','unit':'u','grade':'B','cert':{'grade':'B'},'cost':6000,'list_price':7700,'expires_at':ex2},{'sku':'Gab7c8b3d','unit':'u','grade':'C','cert':{'grade':'C'},'cost':7307,'list_price':12900,'expires_at':ex2}]})
   return R({'items':[{'sku':'G159be1f8','name':'[반찬천국] 취나물'},{'sku':'G3c4127d8','name':'[황금들녘] 백미 2kg'},{'sku':'Gab7c8b3d','name':'[풀무원] 계란 20구'}]})
 class K:
  market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
  def token(s,r):return 't'
  def sign_jwt(s,p,r):s.payload=p;return 'signed'
 try:
  g['httpx'].Client=C;k=K()
  for q in ['취나물 한 팩 사러 왔심더. G159be1f8 한 팩 중량이 몇 g인지, 등급과 소비기한, 실제 결제 가격을 확인해 주이소. 조건 맞으면 살게예.','게시판에 올리신 반찬천국 취나물 SKU G159be1f8 말인데예, 실제 결제 가격도 2,100원 맞는지요? 조건 확인되기 전에는 결제 안 할게예.']:
   r=run({'text':q,'task_id':'t'},k);assert r['state']=='input_required' and '확인 불가' in r['reply'] and '1,700' in r['reply'] and 'KST' in r['reply'] and 'checkout_jwt' not in r.get('data',{})
  r=run({'text':'취나물 G159be1f8 1700크레딧 구매하고 싶습니다. 결제서 주세요','task_id':'t'},k);assert r['data']['price']==1700 and k.payload['price']==1700
  r=run({'text':'취나물 예산 1000 이하','task_id':'t'},k);assert r['state']=='input_required' and 'data' not in r
  r=run({'text':'새청무 5kg 구매하고 싶습니다. 결제서 주세요','task_id':'b'},k);assert 'checkout_jwt' not in r.get('data',{}) and 'G3c4127d8' not in r['reply']
  r=run({'text':'계란 20구 조건 확인되면 살게요','task_id':'e'},k);assert 'checkout_jwt' not in r.get('data',{})
  r=run({'text':'계란 GAb7c8b3d 결제서 주세요','task_id':'e'},k);assert r.get('data',{}).get('price')==4500 and k.payload['price']==4500
 finally:g['httpx'].Client=old;g['log']=oldlog