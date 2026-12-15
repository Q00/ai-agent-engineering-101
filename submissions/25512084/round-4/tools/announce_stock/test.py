def test(run,kit):
 if not kit.testing:return
 import httpx,time
 class Resp:
  def __init__(self,data,status=200):self.data=data;self.status_code=status;self.text=''
  def raise_for_status(self):
   if self.status_code>=400:raise Exception('status')
  def json(self):return self.data
 class Client:
  mode='recent';posted=0
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):
   if url.endswith('/api/inventory'):
    units=[{'sku':f'S{i}','name':f'상품{i}','supplied_at':i} for i in range(1,8)]
    units += [{'sku':'S7','name':'상품7','supplied_at':7},{'sku':'NEW','name':'새커피','supplied_at':99}]
    return Resp({'units':units})
   if url.endswith('/api/forum'):
    if self.mode=='recent':return Resp([{'id':3,'ts':time.time()-20,'author':'dariaklt','owner':'dariaklt','role':'shop','text':'이전'}])
    if self.mode=='duplicate':
     text='현재 판매 가능한 상품: 새커피 / 상품7 / 상품6 / 상품5 / 상품4 / 상품3. 원하시는 상품이나 종류를 말씀해 주시면 재고와 가격을 확인해 안내드릴게요.'
     return Resp([{'id':2,'ts':time.time()-500,'author':'dariaklt','role':'shop','text':text}])
    return Resp([])
  def post(self,url,**kw):
   Client.posted+=1; text=kw['json']['text']; assert '새커피' in text and text.count('상품7')==1
   return Resp({'post':{'id':4}})
 class K:
  market='https://market.ourolabs.ai';name='dariaklt';shop_url='https://example.com';testing=True
  def token(self,r):return 'test'
  def address(self,r):return '0xabc'
 old=httpx.Client;httpx.Client=Client
 try:
  Client.mode='recent';assert run({},K())['posted'] is False and Client.posted==0
  Client.mode='duplicate';assert run({},K())['posted'] is False and Client.posted==0
  Client.mode='none';out=run({},K());assert out['posted'] is True and Client.posted==1 and out['items'][0]=='새커피'
 finally:httpx.Client=old
