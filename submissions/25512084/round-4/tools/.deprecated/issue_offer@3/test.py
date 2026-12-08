def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client
 class R:
  def raise_for_status(self):pass
  def json(self):return {'body':{'items':[{'sku':'X','unit':'c','grade':'C','expires_at':time.time()+100},{'sku':'X','unit':'a','grade':'A','expires_at':time.time()+200}]}}
 class C:
  def __init__(self,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,*a,**k):return R()
 class K:
  market='https://market.ourolabs.ai';name='x';shop_url='https://x';testing=True
  def token(self,r):return 'x'
  def sign_jwt(self,p,r):self.p=p;return 'signed'
 try:
  g['httpx'].Client=C;k=K()
  r=run({'sku':'X','grade':'A','price':1000,'task':'t'},k);assert r['unit']=='a' and k.p['claim']=='A'
  assert not run({'sku':'X','grade':'B','price':1000,'task':'t'},k)['ok']
  assert not run({'sku':'X','price':1000,'task':'t'},k)['ok']
 finally:g['httpx'].Client=old
