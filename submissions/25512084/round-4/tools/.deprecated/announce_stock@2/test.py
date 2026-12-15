def test(run,kit):
 if not kit.testing:return
 class Resp:
  def __init__(self,data,status=200):self.data=data;self.status_code=status
  def raise_for_status(self):
   if self.status_code>=400:raise AssertionError('unexpected status')
  def json(self):return self.data
 class Client:
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):return Resp({'units':[{'name':'단팥빵'},{'name':'고구마스틱'}]})
  def post(self,url,**kw):
   assert '단팥빵' in kw['json']['text'] and '고구마스틱' in kw['json']['text']
   assert 'refs' not in kw['json']
   return Resp({'post':{'id':'test'}})
 import httpx
 old=httpx.Client;httpx.Client=Client
 try:
  result=run({},kit)
  assert result['posted']
 finally:httpx.Client=old
