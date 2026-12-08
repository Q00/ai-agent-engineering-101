def test(run,kit):
 from types import SimpleNamespace
 from unittest.mock import patch
 import json
 def unit(s,name,category,price=20000,cost=1000):return {'sku':s,'name':name,'category':category,'list_price':price,'cost':cost,'unit':'u'+s}
 water=unit('G00b8acf0','몽베스트 생수 2L','식품>음료>생수',5400,3000)
 eggs=unit('G02595b69','Fresh 한끼해줘 1+등급란 40구 특란','식품>계란/유제품>계란')
 kimchi=unit('G02f9f99c','한상궁 총각김치','식품>반찬>김치')
 tofu=unit('G5c96ee78','실큰두부 300g','식품>반찬>두부')
 catalog=[water,eggs,kimchi,tofu]
 units=[water,eggs,kimchi,tofu]
 for text,sku in [('생수 있어요?','G00b8acf0'),('달걀 있나요?','G02595b69'),('알타리김치 있어요?','G02f9f99c'),('순두부 있나요?','G5c96ee78')]:
  r=run({'_test':True,'text':text,'units':units,'catalog':catalog},SimpleNamespace(testing=True))
  assert r['selected']['sku']==sku,(text,r)
 class Resp:
  def __init__(self,data):self.data=data
  def raise_for_status(self):pass
  def json(self):return self.data
 class Client:
  def __init__(self,*a,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,headers=None):
   if url.endswith('/api/inventory'):return Resp({'units':[water]})
   if url.endswith('/api/catalog'):return Resp(catalog)
   raise AssertionError(url)
 signed={}
 def sign_jwt(payload,role):
  signed.update(payload)
  assert role=='shop'
  return 'test.jwt.signature'
 k=SimpleNamespace(testing=False,market='https://market.ourolabs.ai',name='dariaklt',shop_url='https://shop.example',token=lambda role:'test-token',sign_jwt=sign_jwt)
 with patch('httpx.Client',Client):
  out=run({'text':'생수 있어요?'},k)
 assert out['state']=='completed' and out['data']['sku']=='G00b8acf0'
 assert out['data']['price']==5400 and out['data']['checkout_jwt']=='test.jwt.signature'
 assert signed.get('private') is True, signed
 assert signed['unit']==water['unit'] and signed['item']==water['sku']
 assert run({'_test':True,'text':'생수 있어요?','units':[unit('bad','생수','음료',5400,6000)],'catalog':[]},SimpleNamespace(testing=True))['selected'] is None
