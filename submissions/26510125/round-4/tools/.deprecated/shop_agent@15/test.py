def test(run,kit):
 import httpx,os,time
 class R:
  headers={}
  def __init__(self,x):self.x=x
  def raise_for_status(self):pass
  def json(self):return self.x
 now=int(time.time())
 def u(s,n,cost=1000):return {'unit':s,'sku':s,'name':n,'category':'식품','list_price':10000,'kind':'food','cost':cost,'grade':'A','expires_at':now+100000,'cert':{'original':s}}
 units=[u('G11111111','계란 20구'),u('G22222222','우유 1팩'),u('G33333333','쌀 5kg'),u('G44444444','김치'),u('G55555555','생수')]
 original=httpx.get
 def get(url,**kw):return R({'units':units,'restock':{'opens_at':now+1000}} if 'inventory' in url else {'entries':[]})
 httpx.get=get
 try:
  if os.path.exists('holds.json'):os.unlink('holds.json')
  def call(text,owner):return run({'text':text,'context_id':owner},kit)
  a=call('라면 있나요','a');assert '없음' in a['reply'] and '도매' in a['reply'] and 'data' not in a
  b=call('계란과 우유 주세요','b');assert len(b['data']['checkout_jwts'])==2 and '계란' in b['reply'] and '우유' in b['reply']
  c=call('할인해 주세요','b');assert 'data' in c
  c2=call('더 깎아 주세요','b');assert 'data' not in c2
  d=call('G33333333 있나요','d');assert '쌀' in d['reply'] and '계란' not in d['reply']
  e=call('뭐 있어요?','e');assert len(e['data']['checkout_jwts'])>=1
  units.append(u('G66666666','과자',6200));q=call('과자 주세요','q');assert 'data' in q
  q2=call('깎아 주세요','q');assert 'data' not in q2 and '어렵' in q2['reply']
 finally:httpx.get=original
