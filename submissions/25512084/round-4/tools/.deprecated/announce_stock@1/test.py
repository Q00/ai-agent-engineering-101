def test(run,kit):
 if not kit.testing:return
 class Resp:
  def __init__(self,data):self.data=data
  def raise_for_status(self):pass
  def json(self):return self.data
 class Client:
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):return Resp({'units':[{'name':'몽베스트 무라벨 생수'}]})
  def post(self,url,**kw):assert '생수' in kw['json']['text'];return Resp({'post':{'id':'p'}})
 import httpx
 old=httpx.Client;httpx.Client=Client
 try:assert run({},kit)['posted']
 finally:httpx.Client=old
