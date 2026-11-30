def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return []
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try: assert run({},kit)['rows']==0
 finally: httpx.get=old
