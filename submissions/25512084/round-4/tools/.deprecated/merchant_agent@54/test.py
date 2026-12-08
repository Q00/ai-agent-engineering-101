def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda x:None
 expiry=int(time.time()+50*3600)
 class R:
  def __init__(self,x):self.x=x
  def json(self):return self.x
 class C:
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):return R({'units':[{'sku':'G02f9f99c','unit':'u','grade':'C','cert':{'grade':None},'cost':10456,'list_price':14500,'expires_at':expiry}]} if 'inventory' in url else {'items':[{'sku':'G02f9f99c','name':'총각김치 2kg'}]})
 class K:
  market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
  def token(self,r):return 'token'
  def sign_jwt(self,p,r):self.payload=p;return 'signed'
 try:
  g['httpx'].Client=C;k=K();r=run({'text':'G02f9f99c 5700크레딧','task_id':'t'},k)
  assert r['data']['price']==5700 and k.payload['task']=='t' and k.payload['unit']=='u'
  assert '2kg' in r['reply'] and str(expiry) in r['reply'] and '원본 인증서 등급 미표기' in r['reply']
  assert run({'text':'G02f9f99c 1000크레딧','task_id':'t'},k)['state']=='input_required'
 finally:g['httpx'].Client=old;g['log']=oldlog
 return True