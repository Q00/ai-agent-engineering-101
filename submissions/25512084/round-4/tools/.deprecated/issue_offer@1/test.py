def test(run,kit):
 import time
 g=run.__globals__;old=g['httpx'].Client;oldlog=g['log'];g['log']=lambda x:None
 ex=int(time.time()+40*3600)
 class R:
  def __init__(s,x):s.x=x
  def json(s):return s.x
 class C:
  def __init__(s,**k):pass
  def __enter__(s):return s
  def __exit__(s,*a):pass
  def get(s,url,**k):
   if 'inventory' in url:return R({'items':[{'sku':'Gab7c8b3d','unit':'u-1','grade':'C','expires_at':ex,'list_price':12900}]})
   return R({'items':[{'sku':'Gab7c8b3d','name':'계란 20구'}]})
 class K:
  market='https://market.ourolabs.ai';name='dariaklt';shop_url='https://shop'
  def token(s,r):return 't'
  def sign_jwt(s,p,r):s.payload=p;return 'signed'
 try:
  g['httpx'].Client=C;k=K()
  r=run({'sku':'Gab7c8b3d','price':7400,'task':'t1'},k);assert r['ok'] and r['checkout_jwt']=='signed' and k.payload['price']==7400 and r['net']==7116
  r=run({'sku':'Gab7c8b3d','price':100,'task':'t2'},k);assert not r['ok'] and r['error']=='net_not_positive'
  r=run({'sku':'G00000000','price':5000,'task':'t3'},k);assert not r['ok'] and r['error']=='no_live_inventory'
 finally:g['httpx'].Client=old;g['log']=oldlog