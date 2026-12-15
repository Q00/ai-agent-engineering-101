import os,json,hashlib,httpx
try: import fcntl
except Exception: fcntl=None
try: import msvcrt
except Exception: msvcrt=None
SKU='G0026722f'; UNIT='u-668328692249'; STATE='checkout_state_v3.json'; SH='e783887ce8c6e9437062b02a26f6bd31e1158d7ac90d97e395cb717d6e18e0ad'; JH='a6d855531926d154c9bd29b1f0e9ad834ed683fcb242b3979e1d97260c85f3a3'
def lk(p):
 f=open(p,'a+b')
 if fcntl: fcntl.flock(f.fileno(),fcntl.LOCK_EX)
 elif msvcrt: f.seek(0); f.write(b'0'); f.flush(); f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_LOCK,1)
 else: f.close(); raise RuntimeError('locking_unavailable')
 return f
def ul(f):
 if fcntl: fcntl.flock(f.fileno(),fcntl.LOCK_UN)
 elif msvcrt: f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
 f.close()
def get(k,p):
 r=httpx.get(k.market+p,headers={'authorization':'Bearer '+k.token('shop')},timeout=10)
 if r.status_code!=200: raise RuntimeError('http')
 return r.json()
def valid(k,rec):
 if hashlib.sha256(open(STATE,'rb').read()).hexdigest()!=SH: raise RuntimeError('authority_hash')
 if rec.get('sku')!=SKU or rec.get('unit')!=UNIT or rec.get('state')!='SIGNED': raise RuntimeError('authority')
 if hashlib.sha256(rec.get('jwt','').encode()).hexdigest()!=JH: raise RuntimeError('jwt_hash')
 inv=get(k,'/api/inventory'); items=inv.get('items',inv.get('inventory',[]))
 x=[z for z in items if z.get('sku')==SKU and z.get('unit')==UNIT]
 if len(x)!=1 or x[0].get('stock',1)<1 or x[0].get('grade')!='A' or x[0].get('price')!=4500: raise RuntimeError('inventory_terms')
 ch=get(k,'/api/chain')
 if not ch.get('credit_wei'): raise RuntimeError('chain_scale')
 sh=get(k,'/api/shops'); rows=sh.get('shops',sh.get('items',[]))
 if not any((z.get('url') or z.get('shop_url','')).rstrip('/')==k.shop_url.rstrip('/') for z in rows): raise RuntimeError('shop_unregistered')
def run(a,k):
 if k.testing or not isinstance(a,dict): return {'state':'rejected','reason':'fixture_or_invalid'}
 try:
  st=json.loads(open(STATE,encoding='utf-8').read()); rec=next(iter(st['reservations'].values())); valid(k,rec)
  text=str(a.get('text','')).strip(); task=a.get('task_id'); data=a.get('data') if isinstance(a.get('data'),dict) else {}
  if text!=SKU+' 구매합니다' or data.get('sku',SKU)!=SKU or not isinstance(task,str) or not task: return {'state':'completed','reply':'검증된 재고가 있습니다. SKU '+SKU+' 구매 의사를 정확히 말씀해 주세요.','data':{'sku':SKU,'claimed':False}}
  f=lk('adoption_claim.lock')
  try:
   if os.path.exists('adoption_claim.json'):
    c=json.load(open('adoption_claim.json',encoding='utf-8'))
    if c.get('phase')!='CLAIMED' or c.get('task_id')!=task or c.get('terms')!={'price':4500,'currency':'credits'}: raise RuntimeError('claim_conflict')
   else:
    c={'schema':'adoption-claim-v1','phase':'CLAIMED','authority_hash':SH,'jwt_hash':JH,'task_id':task,'sku':SKU,'unit':UNIT,'text':text,'terms':{'price':4500,'currency':'credits'}}
    with open('adoption_claim.json.tmp','w',encoding='utf-8') as w: json.dump(c,w,sort_keys=True,separators=(',',':')); w.flush(); os.fsync(w.fileno())
    os.replace('adoption_claim.json.tmp','adoption_claim.json')
  finally: ul(f)
  return {'state':'completed','reply':'구매 요청용 기존 검증 checkout을 전달합니다. 구매자 측 주문과 결제를 진행해 주세요.','data':{'checkout_jwt':rec['jwt']}}
 except Exception as e: return {'state':'rejected','reason':str(e)}
