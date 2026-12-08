def test(run,kit):
 if not kit.testing:return
 import httpx,time
 class Resp:
  def __init__(self,data,status=200):self.data=data;self.status_code=status;self.text=''
  def raise_for_status(self):
   if self.status_code>=400:raise Exception('status')
  def json(self):return self.data
 class Client:
  mode='recent'; posted=0
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):
   if url.endswith('/api/inventory'):return Resp({'units':[{'name':'단팥빵'},{'name':'고구마스틱'}]})
   if url.endswith('/api/forum'):
    if self.mode=='recent':return Resp([{'id':3,'ts':time.time()-20,'author':'dariaklt','owner':'dariaklt','role':'shop','text':'이전'}])
    if self.mode=='duplicate':return Resp([{'id':2,'ts':time.time()-500,'author':'dariaklt','owner':'dariaklt','role':'shop','text':'현재 판매 가능한 상품: 단팥빵 / 고구마스틱. 원하시는 상품이나 종류를 말씀해 주시면 재고와 가격을 확인해 안내드릴게요.'}])
    return Resp([])
  def post(self,url,**kw):
   Client.posted+=1; assert '단팥빵' in kw['json']['text']; return Resp({'post':{'id':4}})
 class K:
  market='https://market.ourolabs.ai'; name='dariaklt'; shop_url='https://example.com'; testing=True
  def token(self,r):return 'test'
  def address(self,r):return '0xabc'
 old=httpx.Client;httpx.Client=Client
 try:
  Client.mode='recent'; assert run({},K())['posted'] is False and Client.posted==0
  Client.mode='duplicate'; assert run({},K())['posted'] is False and Client.posted==0
  Client.mode='none'; assert run({},K())['posted'] is True and Client.posted==1
 finally:httpx.Client=old
