def test(run,kit):
 from types import SimpleNamespace
 from unittest.mock import patch
 import io,json,builtins
 def unit(s,name,category,price=20000,cost=1000):return {'sku':s,'name':name,'category':category,'list_price':price,'cost':cost,'unit':'u'+s}
 water=unit('G00b8acf0','몽베스트 생수 2L','식품>음료>생수',5400,3000);eggs=unit('G02595b69','Fresh 한끼해줘 1+등급란 40구 특란','식품>계란/유제품>계란');kimchi=unit('G02f9f99c','한상궁 총각김치','식품>반찬>김치');tofu=unit('G5c96ee78','실큰두부','식품>두부')
 def m(text,units):return run({'_test':True,'text':text,'units':units,'catalog':[]},SimpleNamespace(testing=True))
 assert m('생수 있어요?',[water])['selected']['sku']==water['sku'];assert m('달걀 있나요?',[eggs])['selected']['sku']==eggs['sku'];assert m('김치 있나요?',[kimchi])['selected']['sku']==kimchi['sku'];assert m('두부 있나요?',[tofu])['selected']['sku']==tofu['sku'];assert m('생수 있어요?',[])['selected'] is None
 captured={}
 class Buffer(io.StringIO):
  def close(self):pass
 buf=Buffer()
 class Resp:
  def __init__(self,obj):self.obj=obj
  def raise_for_status(self):pass
  def json(self):return self.obj
 class Client:
  def __init__(self,timeout):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,headers=None):return Resp({'units':[water]} if url.endswith('/api/inventory') else [])
 fake_http=SimpleNamespace(Client=Client);mockkit=SimpleNamespace(testing=False,market='https://market.invalid',name='dariaklt',shop_url='https://shop.invalid',token=lambda role:'mock',sign_jwt=lambda payload,role:(captured.update(payload=payload) or 'mock.jwt'))
 original_open=builtins.open
 def fake_open(file,mode='r',*a,**kw):
  if str(file)=='logs/customer_activity.jsonl' and 'a' in mode:return buf
  return original_open(file,mode,*a,**kw)
 with patch.dict(run.__globals__,{'httpx':fake_http}):
  with patch('builtins.open',side_effect=fake_open),patch('os.makedirs'):result=run({'text':'생수 있어요?','task_id':'regression'},mockkit)
 assert result['state']=='completed' and captured['payload']['private'] is True and captured['payload']['item']==water['sku']
 row=json.loads(buf.getvalue().splitlines()[0]);assert row['outcome']=='checkout_issued' and row['matched_sku']==water['sku'] and row['offered_price']==5400;assert 'checkout_jwt' not in buf.getvalue();assert 'secret' not in run.__globals__['sanitize']('token=secret')