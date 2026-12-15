def test(run,kit):
 import json
 class C:
  def __init__(s,payloads):s.p=payloads;s.i=0
  def __enter__(s):return s
  def __exit__(s,*a):return False
  def get(s,url,params=None):
   class R:
    status_code=200
    def __init__(s2,o):s2.o=o
    def json(s2):return s2.o
    @property
    def text(s2):return json.dumps(s2.o)
   o=s.p[min(s.i,len(s.p)-1)];s.i+=1
   return R(o)
 payloads=[
  [{'seq':1,'ts':1,'kind':'settle','data':{'shop':'dariaklt','amount':2166,'item':'G1'}},{'seq':2,'ts':2,'kind':'supply','data':{'amount':5000}}],
  []
 ]
 import sys
 g=run.__globals__
 old=g['httpx'].Client
 g['httpx'].Client=lambda *a,**k:C(payloads)
 try:
  r=run({'target_amount':2166,'tolerance':10},kit)
  assert r['ok']
  assert r['scanned']==2, r['scanned']
  assert r['target_hit_count']==1, r['target_hit_count']
  assert r['our_event_count']==1, r['our_event_count']
 finally:
  g['httpx'].Client=old
 return True
