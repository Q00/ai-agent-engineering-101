def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  def raise_for_status(self):pass
  def json(self):return [{'seq':1,'kind':'supply','data':{'shop':kit.name,'total':12}},{'seq':2,'kind':'sale','data':{}}]
 try:
  httpx.get=lambda *a,**k:R()
  x=run({},kit);assert x['ok'] and x['contiguous_from_one'] and len(x['supply'])==1
  class Bad(R):
   def json(self):return [{'seq':2,'kind':'supply','data':{'shop':kit.name}}]
  httpx.get=lambda *a,**k:Bad()
  assert not run({},kit)['contiguous_from_one']
  def fail(*a,**k):raise RuntimeError('offline')
  httpx.get=fail;assert not run({},kit)['ok']
 finally:httpx.get=old
