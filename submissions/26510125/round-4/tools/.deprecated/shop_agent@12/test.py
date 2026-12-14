def test(run,kit):
 import httpx,time,uuid,json,os
 original=httpx.get
 prefix=uuid.uuid4().hex[:8]
 now=int(time.time())
 def unit(s,n,cost=1000): return {'unit':prefix+s,'sku':s,'name':n,'category':'식품>'+n,'kind':'food','cost':cost,'list_price':3000,'grade':'A','expires_at':now+36000,'cert':{'sig':'test'}}
 units=[unit('G11111111','신선한 우유'),unit('G22222222','햅쌀 백미'),unit('G33333333','달걀 계란'),unit('G44444444','생수'),unit('G55555555','김치')]
 class Response:
  status_code=200
  def __init__(self,x): self.x=x
  def raise_for_status(self): pass
  def json(self): return self.x
 def get(url,**kw): return Response({'units':units,'restock':{'opens_at':now+1200}} if url.endswith('/api/inventory') else [])
 httpx.get=get
 try:
  def call(t): return run({'text':t,'context_id':prefix},kit)
  a=call('라면 있나요'); assert '없음' in a['reply'] and '도매 창' in a['reply'] and 'data' not in a
  b=call('우유와 쌀 그리고 라면 주세요'); assert '우유' in b['reply'] and '쌀' in b['reply'] and '라면' in b['reply'] and len(b['data']['checkout_jwts'])==2
  c=call('우유 할인해 주세요'); assert 'checkout_jwt' in c.get('data',{})
  c2=call('우유 할인해 주세요'); assert '할인' in c2['reply'] and 'data' not in c2
  units[1]['cost']=2700
  c3=call('쌀 할인해 주세요'); assert '할인' in c3['reply'] and 'data' not in c3
  d=call('G33333333 주세요'); assert '계란' in d['reply'] and '우유' not in d['reply'] and '쌀' not in d['reply']
  e=call('안녕하세요 뭐 있어요?'); assert len(e.get('data',{}).get('checkout_jwts',[]))==5
 finally: httpx.get=original
