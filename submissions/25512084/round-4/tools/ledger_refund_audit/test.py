def test(run,kit):
 import json
 class R:
  def __init__(s,o,code=200):s.o=o;s.status_code=code
  def json(s):return s.o
  @property
  def text(s):return json.dumps(s.o)
 class C:
  def __init__(s):s.i=0
  def __enter__(s):return s
  def __exit__(s,*a):return False
  def get(s,url,params=None,headers=None):
   s.i+=1
   if s.i>1:return R([])
   return R([
    {'seq':1,'ts':1,'kind':'settle','data':{'shop':'dariaklt','amount':2166,'buyer':'b1','order':'o-1','unit':'u-1'}},
    {'seq':2,'ts':2,'kind':'broken','data':{'shop':'dariaklt','buyer':'b2','order':'o-2','unit':'u-2','hours_after_sale':5,'amount':2166}},
    {'seq':3,'ts':3,'kind':'supply','data':{'shop':'dariaklt','total':7943,'sku':'G1'}}])
 g=run.__globals__
 old=g['httpx'].Client
 g['httpx'].Client=lambda *a,**k:C()
 try:
  r=run({'target_amount':2166},kit)
  assert r['ok'],r
  assert r['scanned']==3,r['scanned']
  assert r['broken_count']==1,r['broken_count']
  assert r['our_settle_n']==1 and r['our_settle_sum']==2166,r['our_settles']
  assert r['our_supply_sum']==7943,r['our_supply_sum']
  assert len(r['text_hits'])>=2,r['text_hits']
 finally:
  g['httpx'].Client=old
 return True
