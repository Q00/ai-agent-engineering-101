def test(run,kit):
 from types import SimpleNamespace
 from unittest.mock import patch
 def unit(s,name,category,price=20000,cost=1000):return {'sku':s,'name':name,'category':category,'list_price':price,'cost':cost,'unit':'u'+s}
 water=unit('G00b8acf0','몽베스트 생수 2L','식품>음료>생수',5400,3000)
 eggs=unit('G02595b69','Fresh 한끼해줘 1+등급란 40구 특란','식품>계란/유제품>계란')
 kimchi=unit('G02f9f99c','한상궁 총각김치','식품>반찬>김치')
 assert run({'_test':True,'text':'생수 있어요?','units':[water],'catalog':[]},kit)['selected']['sku']=='G00b8acf0'
 assert run({'_test':True,'text':'달걀 있나요?','units':[eggs],'catalog':[]},kit)['selected']['sku']==eggs['sku']
 assert run({'_test':True,'text':'김치 추천해 주세요','units':[kimchi],'catalog':[]},kit)['selected']['sku']==kimchi['sku']
 signed={}
 class Response:
  def __init__(self,obj):self.obj=obj
  def raise_for_status(self):pass
  def json(self):return self.obj
 class Client:
  def __init__(self,**kwargs):pass
  def __enter__(self):return self
  def __exit__(self,*args):pass
  def get(self,url,**kwargs):
   if url.endswith('/api/inventory'):return Response({'units':[water]})
   return Response([])
 fake=SimpleNamespace(testing=False,market='https://market.ourolabs.ai',name='testshop',shop_url='https://shop.example',token=lambda role:'test-token',sign_jwt=lambda payload,role:(signed.update(payload=payload,role=role) or 'test.jwt.signature'))
 with patch('httpx.Client',Client):result=run({'text':'생수 있어요?'},fake)
 assert result['state']=='completed' and result['data']['sku']==water['sku']
 assert result['data']['price']==5400 and result['data']['checkout_jwt']=='test.jwt.signature'
 assert signed['role']=='shop' and signed['payload']['private'] is True
 assert signed['payload']['item']==water['sku'] and signed['payload']['price']==5400
