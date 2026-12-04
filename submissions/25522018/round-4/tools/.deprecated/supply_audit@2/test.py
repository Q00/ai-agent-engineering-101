def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  def __init__(self,v):self.v=v
  def raise_for_status(self):pass
  def json(self):return self.v
 a={'seq':1,'prev':'0'*64,'hash':'a','round':4,'kind':'supply','data':{'shop':kit.name,'total':12}}
 b={'seq':2,'prev':'a','hash':'b','round':4,'kind':'sale','data':{}}
 try:
  httpx.get=lambda *a,**k:R({0:[globals_a],1:[globals_b],2:[]}[k['params']['after']])
  globals_a,globals_b=a,b
  x=run({},kit);assert x['ok'] and x['rows']==2 and len(x['supply'])==1
  globals_b=dict(b,prev='bad');assert not run({},kit)['ok']
  def fail(*a,**k):raise RuntimeError('offline')
  httpx.get=fail;assert not run({},kit)['ok']
 finally:httpx.get=old
