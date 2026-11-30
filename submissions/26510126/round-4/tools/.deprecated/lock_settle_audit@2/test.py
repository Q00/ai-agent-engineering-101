def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return []
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try:
  x=run({},kit); assert x['rows']==0 and isinstance(x['locks'],dict)
 finally: httpx.get=old
