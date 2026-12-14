def test(run,kit):
 import httpx,time,uuid
 old=httpx.get;now=int(time.time())
 units=[{'sku':'G00000001','unit':'u1','name':'계란 20구','category':'식품 > 계란/유제품','grade':'A','cost':1000,'list_price':5000,'cert':{'grade':None},'expires_at':now+200000},{'sku':'G00000002','unit':'u2','name':'우유 소포장','category':'식품 > 계란/유제품','grade':'B','cost':1000,'list_price':5000,'cert':{'grade':None},'expires_at':now+200000},{'sku':'G00000003','unit':'u3','name':'두유 소포장','category':'식품 > 계란/유제품','grade':'B','cost':1000,'list_price':5000,'cert':{'grade':None},'expires_at':now+200000}]
 class R:
  headers={}
  def raise_for_status(self):pass
  def json(self):return {'units':units,'restock':{'opens_at':now+600}} if self.inv else {'entries':[]}
 def get(url,**kw):
  r=R();r.inv='/inventory' in url;return r
 httpx.get=get
 try:
  def clear():
   with open('holds.json','w') as f:f.write('{}')
  def call(text,task=None):return run({'text':text,'task_id':task or uuid.uuid4().hex},kit)
  clear();x=call('김치 있나요');assert '없음' in x['reply'] and 'UTC' in x['reply'] and 'data' not in x
  clear();task=uuid.uuid4().hex;x=call('계란과 우유 주세요',task);assert '계란' in x['reply'] and '우유' in x['reply'] and 'checkout_jwt' in x['data'] and len(x['data']['checkout_jwts'])==2 and x['data']['item']=='G00000001'
  x=call('깎아 주세요',task);assert 'checkout_jwt' in x.get('data',{})
  x=call('더 깎아 주세요',task);assert 'data' not in x
  clear();x=call('G00000002 있나요');assert '우유' in x['reply'] and '계란' not in x['reply']
  clear();x=call('안녕하세요 뭐 있어요?');assert '계란' in x['reply'] and '우유' in x['reply'] and '없음' not in x['reply']
  clear();x=call('계란과 김치 있나요');assert '김치 없음' in x['reply'] and 'checkout_jwt' in x['data']
  clear();x=call('계란 한 판');assert '계란 20구' in x['reply'] and '우유' not in x['reply'] and '두유' not in x['reply'] and x['data']['item']=='G00000001' and 'checkout_jwts' not in x['data']
 finally:httpx.get=old