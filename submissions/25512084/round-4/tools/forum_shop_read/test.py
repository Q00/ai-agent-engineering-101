def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self): pass
  def json(self): return [{'id':1,'text':'테스트'},{'id':2,'text':'다른 글'}]
 old=httpx.get
 httpx.get=lambda *a,**k:R()
 try:
  assert run({'id':1},kit)['posts']==[{'id':1,'text':'테스트'}]
 finally:httpx.get=old
