def test(run, kit):
 import httpx
 old=httpx.get
 class R:
  status_code=200
  headers={}
  def json(self): return {'open':False,'opens_at':123}
 httpx.get=lambda *a,**k:R()
 try:
  r=run({},kit); assert r['body']['opens_at']==123 and r['status']==200
 finally: httpx.get=old
