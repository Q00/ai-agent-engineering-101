import os,uuid,hashlib,time
def test(run,kit):
 class Old:
  def __init__(s):s.calls=[]
  def run(s,a,k):
   s.calls.append(a['text'])
   if a['text']=='상품 정보':return {'reply':'상품 | SKU G12345678 | 가격 6,900크레딧 | 등급 A | 소비기한 내일','state':'input_required'}
   return {'reply':'ok','state':'input_required'}
 old=Old();g=run.__globals__;orig=g['_old'];g['_old']=lambda:old;t='test-'+str(uuid.uuid4())
 try:
  run({'text':'상품 정보','task_id':t},kit);run({'text':'그 조건으로 결제서 보내주세요','task_id':t},kit);assert 'G12345678 A등급 6900크레딧' in old.calls[-1]
  n=len(old.calls);r=run({'text':'그 상품 B등급 결제서 주세요','task_id':t},kit);assert len(old.calls)==n and r['state']=='input_required'
  run({'text':'그 조건으로 결제서 주세요','task_id':t+'other'},kit);assert old.calls[-1]=='그 조건으로 결제서 주세요'
  run({'text':'김치 결제서 주세요','task_id':t},kit);assert old.calls[-1]=='김치 결제서 주세요'
  class Resp:
   def raise_for_status(self):pass
   def json(self):return {'items':[{'sku':'G35745411','grade':'B','expires_at':time.time()+1000}]}
  class Client:
   def __init__(self,**kw):pass
   def __enter__(self):return self
   def __exit__(self,*x):pass
   def get(self,*x,**kw):return Resp()
  origc=g['httpx'].Client;g['httpx'].Client=Client
  try:
   r=run({'text':'쌈채소나 나물류 있나요?','task_id':t},kit);assert '시금치' in r['reply'] and 'data' not in r and r['state']=='input_required'
  finally:g['httpx'].Client=origc
 finally:
  g['_old']=orig
  for x in (t,t+'other'):
   p='data/conversation_'+hashlib.sha256(x.encode()).hexdigest()+'.json'
   if os.path.exists(p):os.unlink(p)
