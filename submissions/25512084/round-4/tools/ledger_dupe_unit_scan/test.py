def test(run,kit):
 class R:
  def __init__(s,o,c=200):s.o=o;s.status_code=c
  def json(s):return s.o
 class C:
  def __init__(s):s.i=0
  def __enter__(s):return s
  def __exit__(s,*a):return False
  def get(s,url,params=None,headers=None):
   s.i+=1
   if s.i>1:return R([])
   return R([
    {'seq':1,'ts':10,'kind':'settle','data':{'shop':'https://object-isolated-silent-andrews.trycloudflare.com','unit':'u-1','order':'o-1','amount':2166,'buyer':'b1','sku':'G1'}},
    {'seq':2,'ts':20,'kind':'settle','data':{'shop':'https://object-isolated-silent-andrews.trycloudflare.com','unit':'u-1','order':'o-1','amount':2166,'buyer':'b2','sku':'G1'}},
    {'seq':3,'ts':30,'kind':'settle','data':{'shop':'https://x.trycloudflare.com','unit':'u-2','order':'o-2','amount':500,'buyer':'b3'}}])
 g=run.__globals__;old=g['httpx'].Client;g['httpx'].Client=lambda *a,**k:C()
 try:
  r=run({'target':2166},kit)
  assert r['ok'],r
  assert r['scanned']==3,r['scanned']
  assert len(r['dup_units'])==1 and r['dup_units'][0]['unit']=='u-1',r['dup_units']
  assert len(r['dup_orders'])==1 and r['dup_orders'][0]['order']=='o-1',r['dup_orders']
  assert len(r['target_hits'])==2,r['target_hits']
 finally:g['httpx'].Client=old
 return True
