def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':[{'name':'쌀','grade':'C'}]}
 old=httpx.get;httpx.get=lambda *a,**k:R()
 try:
  r=run({},kit);assert r['ok'] and '쌀 C등급' in r['description'] and '가격' in r['description']
 finally:httpx.get=old