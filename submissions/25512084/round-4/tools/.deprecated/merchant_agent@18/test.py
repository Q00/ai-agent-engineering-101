def test(run,kit):
 import httpx
 from unittest.mock import patch
 def unit(s,name,category,price=20000,cost=1000):return {'sku':s,'name':name,'category':category,'list_price':price,'cost':cost,'unit':'u'+s}
 water=unit('G00b8acf0','몽베스트 생수 2L','식품>음료>생수',5400,3000)
 eggs=unit('G02595b69','Fresh 한끼해줘 1+등급란 40구 특란','식품>계란/유제품>계란')
 assert run({'_test':True,'text':'생수 있어요?','units':[water],'catalog':[]},kit)['selected']['sku']==water['sku']
 assert run({'_test':True,'text':'달걀 있나요?','units':[eggs],'catalog':[]},kit)['selected']['sku']==eggs['sku']
 class Response:
  def __init__(self,data):self.data=data
  def raise_for_status(self):pass
  def json(self):return self.data
 class Client:
  def __init__(self,*a,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):return Response({'units':[water]} if url.endswith('/api/inventory') else [])
 class FakeKit:
  testing=False;market='https://market.ourolabs.ai';name='test-shop';shop_url='https://shop.example'
  def token(self,role):return 'mock-token'
  def sign_jwt(self,payload,role):self.payload=payload;return 'mock.jwt'
 fake=FakeKit()
 with patch.object(httpx,'Client',Client):result=run({'text':'생수 있어요?'},fake)
 assert result['state']=='completed' and result['data']['checkout_jwt']=='mock.jwt'
 assert fake.payload['private'] is True and fake.payload['item']==water['sku'] and fake.payload['price']==5400
