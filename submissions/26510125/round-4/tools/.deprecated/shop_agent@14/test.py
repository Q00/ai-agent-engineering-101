def test(run,kit):
 import httpx,time,uuid
 from unittest.mock import patch
 seed=uuid.uuid4().hex
 def unit(s,n,cat,cost=4000):return {'unit':seed+s,'sku':s,'name':n,'category':cat,'list_price':10000,'cost':cost,'kind':'food','grade':'A','cert':{'x':1},'expires_at':int(time.time())+36000}
 units=[unit('G00000001','신선 계란','식품>계란'),unit('G00000002','고소한 우유','식품>우유'),unit('G00000003','건강 두유','식품>두유'),unit('G00000004','햅쌀 백미','식품>쌀'),unit('G00000005','배추 김치','식품>김치')]
 class R:
  status_code=200;headers={}
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 def get(url,**kw):
  if '/inventory' in url:return R({'units':units,'restock':{'opens_at':1800000000}})
  if '/demand' in url:return R([{'category':u['category'],'median_price':8000} for u in units])
  return R([])
 def ask(s,c):return run({'text':s,'context_id':seed+c},kit)
 with patch.object(httpx,'get',get):
  a=ask('과자 있나요','a');assert '없음' in a['reply'] and '도매 창' in a['reply'] and 'data' not in a
  b=ask('계란과 과자 있나요','b');assert '신선 계란' in b['reply'] and '없음: 과자' in b['reply'] and 'checkout_jwt' in b['data']
  b2=ask('우유와 김치 있나요','b2');assert '고소한 우유' in b2['reply'] and '배추 김치' in b2['reply'] and len(b2['data']['checkout_jwts'])==2
  c=ask('계란 할인해주세요','b');assert '6,912' in c['reply'] and 'checkout_jwt' in c['data']
  c2=ask('계란 더 깎아주세요','b');assert '추가 할인' in c2['reply'] and 'data' not in c2
  units[3]['cost']=6900
  c3=ask('쌀 할인해주세요','c3');assert '할인' in c3['reply'] and 'data' not in c3
  d=ask('G00000003 있나요','d');assert '건강 두유' in d['reply'] and '고소한 우유' not in d['reply']
  for u in units:u['unit']+='fresh'
  e=ask('안녕하세요 뭐 있어요?','e');assert sum('최종가' in x for x in e['reply'].splitlines())==5
