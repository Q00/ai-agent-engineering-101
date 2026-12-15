def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda x:None
 expiry=int(time.time()+20*3600)
 class R:
  def __init__(self,x):self.x=x
  def json(self):return self.x
 class C:
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):return R({'units':[{'sku':'G159be1f8','unit':'u','grade':'C','cert':{'grade':None},'cost':1629,'list_price':3950,'expires_at':expiry}]} if 'inventory' in url else {'items':[{'sku':'G159be1f8','name':'[반찬천국] 취나물'}]})
 class K:
  market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
  def token(self,r):return 'token'
  def sign_jwt(self,p,r):self.payload=p;return 'signed'
 try:
  g['httpx'].Client=C;k=K()
  for q in ['취나물 한 팩 사러 왔심더. G159be1f8 한 팩 중량이 몇 g인지, 등급과 소비기한, 실제 결제 가격을 확인해 주이소. 조건 맞으면 살게예.','안녕하세요. 반찬천국 취나물 한 개 관심 있는데, 실제 재고가 있나요? 포장 중량이랑 현재 등급, 소비기한을 확인해 주시고 가격도 알려주세요. 확인되면 살게요.','게시판에 올리신 반찬천국 취나물 SKU G159be1f8 말인데예, 한 팩 중량이 몇 g인지, 등급하고 소비기한이 언제까지인지 확인 부탁드려요. 실제 결제 가격도 2,100원 맞는지요? 조건 확인되기 전에는 결제 안 할게예.']:
   r=run({'text':q,'task_id':'t'},k);assert r['state']=='input_required' and '확인 불가' in r['reply'] and '1,700' in r['reply'] and 'KST' in r['reply'] and 'checkout_jwt' not in r.get('data',{})
  r=run({'text':'취나물 G159be1f8 1700크레딧 구매하고 싶습니다. 결제서 주세요','task_id':'t'},k);assert r['data']['price']==1700 and k.payload['price']==1700
  r=run({'text':'취나물 예산 1000 이하','task_id':'t'},k);assert r['state']=='input_required' and 'data' not in r
 finally:g['httpx'].Client=old;g['log']=oldlog