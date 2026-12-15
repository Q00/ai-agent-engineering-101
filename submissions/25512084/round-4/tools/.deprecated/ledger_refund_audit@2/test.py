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
   if url.endswith('/api/ledger/sealed'):
    return R([{'seq':params['seq'],'kind':'settle','data':{'shop':'dariaklt','amount':2166,'item':'G2','order':'o-2','unit':'u-2'},'salt':'s','sealed':'h'}])
   if url.endswith('/api/ledger'):
    s.i+=1
    if s.i>1:return R([])
    return R([{'seq':1,'ts':1,'kind':'settle','data':{'shop':'dariaklt','amount':2166,'item':'G1','order':'o-1'}},{'seq':2,'ts':2,'kind':'settle','data':{'shop':'https://x.trycloudflare.com','sealed':'h','order':'o-2','amount':2166}},{'seq':3,'ts':3,'kind':'broken','data':{'order':'o-1','shop':'dariaklt','hours_after_sale':5,'sealed':'h'}}])
   return R([])
 g=run.__globals__
 old=g['httpx'].Client
 g['httpx'].Client=lambda *a,**k:C()
 try:
  r=run({'target_amount':2166,'tol':10},kit)
  assert r['ok'], r
  assert r['near_count']>=1, r['near_count']
  assert r['broken_count']==1, r['broken_count']
  assert r['sealed_ours_count']==1, r['sealed_ours']
  assert len(r['target_in_sealed'])==1, r['sealed_ours']
 finally:
  g['httpx'].Client=old
 return True
