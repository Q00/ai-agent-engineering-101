def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client
 class R:
  def __init__(self,p):self.p=p
  def raise_for_status(self):pass
  def json(self):
   if self.p==0:return {'items':[{'sku':'X','unit':str(i),'grade':'C','expires_at':time.time()+100} for i in range(10)]}
   return {'items':[{'sku':'X','unit':'a','grade':'A','expires_at':time.time()+200}]}
 class C:
  def __init__(self,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R(k['params']['page'])
 class K:
  market='https://market.ourolabs.ai';name='x';shop_url='https://x';testing=True
  def token(self,r):return 'x'
  def sign_jwt(self,p,r):self.p=p;return 'signed'
 try:
  g['httpx'].Client=C;k=K()
  r=run({'sku':'X','grade':'A','price':1000,'task':'t'},k);assert r['unit']=='a' and k.p['claim']=='A'
  assert not run({'sku':'X','grade':'B','price':1000,'task':'t'},k)['ok']
 finally:g['httpx'].Client=old
