def test(run,kit):
 import httpx
 old=httpx.get
 class R:
  status_code=200
  def json(self):return {'name':'test'}
 try:
  httpx.get=lambda *a,**k:R()
  assert run({},kit)=={'status':200,'card':{'name':'test'}}
 finally:httpx.get=old
