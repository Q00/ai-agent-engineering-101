def test(run,kit):
 import httpx
 class R:
  def json(self): return {'units':[{'unit':'u','sku':'G1','name':'그릭요거트','cost':100,'expires_at':None,'grade':'A'}]}
 old=httpx.get; httpx.get=lambda *a,**k:R()
 try: assert isinstance(run({'text':'그릭요거트','claimed_from':'x'},kit),dict)
 finally:httpx.get=old