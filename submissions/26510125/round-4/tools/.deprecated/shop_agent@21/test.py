def test(run,kit):
 import httpx,time,os,json
 now=int(time.time()); unit=lambda sku,name,unit,cost=1000: {'sku':sku,'name':name,'unit':unit,'cost':cost,'list_price':10000,'grade':'B','expires_at':now+100000,'category':'식품 > 계란/유제품','cert':{'grade':None}}
 units=[unit('G11111111','계란 20구','egg'),unit('G22222222','우유','milk'),unit('G33333333','두유','soy')]
 class R:
  headers={}
  def __init__(self,x):self.x=x
  def json(self):return self.x
  def raise_for_status(self):pass
 old=httpx.get;sign=kit.sign_jwt
 def get(url,**kw):return R({'units':units,'restock':{'opens_at':now+600}} if '/inventory' in url else {'entries':[]})
 payloads=[]
 def jwt(p,role):payloads.append(p);return 'signed'
 httpx.get=get;kit.sign_jwt=jwt
 try:
  if os.path.exists('holds.json'):os.remove('holds.json')
  def ask(t,task):return run({'text':t,'task_id':task},kit)
  a=ask('김치 있어요?','a');assert '없음' in a['reply'] and '도매 창' in a['reply'] and 'data' not in a
  b=ask('계란 우유 주세요','b');assert '계란' in b['reply'] and '우유' in b['reply'];assert list(b['data'])==['checkout_jwt'];assert 'cert' not in payloads[-1];assert b['reply'].endswith('결제는 buy에 agent "yeonsong2"만 넣으시면 방금 드린 결제서로 됩니다. 결제서 문자열을 옮겨 적지 마세요(한 글자만 달라도 서명이 깨집니다).')
  c=ask('깎아 주세요','b');assert 'checkout_jwt' in c['data'];assert payloads[-1]['price']<payloads[-2]['price'];assert 'data' not in ask('더 깎아 주세요','b')
  d=ask('G33333333 주세요','d');assert '두유' in d['reply'] and '계란' not in d['reply']
  e=ask('뭐 있어요?','e');assert '없음' not in e['reply'] and 'data' in e
  if os.path.exists('holds.json'):os.remove('holds.json')
  f=ask('계란 한 판','f');assert '우유' not in f['reply'] and '두유' not in f['reply']
 finally:
  httpx.get=old;kit.sign_jwt=sign
  if os.path.exists('holds.json'):os.remove('holds.json')