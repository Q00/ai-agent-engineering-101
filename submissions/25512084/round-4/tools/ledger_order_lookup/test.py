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
    {'seq':1,'ts':10,'kind':'settle','data':{'shop':'https://object-isolated-silent-andrews.trycloudflare.com','amount':2166,'buyer':'b1','order':'o-9','unit':'u-9','sku':'G1'}},
    {'seq':2,'ts':20,'kind':'broken','data':{'shop':'https://object-isolated-silent-andrews.trycloudflare.com','order':'o-9','unit':'u-9','sku':'G1','hours_after_sale':5.5}},
    {'seq':3,'ts':30,'kind':'settle','data':{'shop':'https://x.trycloudflare.com','amount':100,'buyer':'b3','order':'o-3'}}])
 g=run.__globals__;old=g['httpx'].Client;g['httpx'].Client=lambda *a,**k:C()
 try:
  r=run({'order':'o-9'},kit)
  assert r['ok'],r
  assert len(r['refund_candidates'])==1,r['refund_candidates']
  assert r['refund_candidates'][0]['settle_amount']==2166,r['refund_candidates']
  assert r['settle_amounts']==[2166],r['settle_amounts']
  assert r['settle_by_order']=={},r['settle_by_order']
 finally:g['httpx'].Client=old
 return True
