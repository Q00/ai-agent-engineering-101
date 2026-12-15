import os,json,hashlib,time,tempfile
try:
 import fcntl
except Exception: fcntl=None
SKU='G0026722f'; UNIT='u-668328692249'; STATE='checkout_state_v3.json'; STATE_HASH='e783887ce8c6e9437062b02a26f6bd31e1158d7ac90d97e395cb717d6e18e0ad'; JWT_HASH='a6d855531926d154c9bd29b1f0e9ad834ed683fcb242b3979e1d97260c85f3a3'
def lockfile(p):
 f=open(p,'a+b');
 if fcntl: fcntl.flock(f,fcntl.LOCK_EX)
 return f
def unlock(f):
 if fcntl: fcntl.flock(f,fcntl.LOCK_UN)
 f.close()
def run(a,k):
 if k.testing:return {'state':'rejected','reason':'fixture_only_no_live_io'}
 if not isinstance(a,dict):return {'state':'rejected','reason':'invalid_request'}
 text=a.get('text',''); data=a.get('data') if isinstance(a.get('data'),dict) else {}; task=a.get('task_id')
 if text.strip()!=SKU+' 구매합니다' or data.get('sku',SKU)!=SKU or not isinstance(task,str) or not task:return {'state':'rejected','reason':'explicit_single_sku_task_required'}
 try:
  raw=open(STATE,'rb').read()
  if hashlib.sha256(raw).hexdigest()!=STATE_HASH:return {'state':'rejected','reason':'authority_hash_mismatch'}
  st=json.loads(raw.decode('utf-8'))
  rs=st.get('reservations',{}); vals=list(rs.values())
  if st.get('schema')!='checkout-state-v3' or len(vals)!=1:return {'state':'rejected','reason':'authority_invalid'}
  rec=vals[0]; jwt=rec.get('jwt'); payload=rec.get('payload')
  if rec.get('unit')!=UNIT or rec.get('sku')!=SKU or rec.get('state')!='SIGNED' or not isinstance(jwt,str) or not isinstance(payload,dict):return {'state':'rejected','reason':'authority_invalid'}
  if hashlib.sha256(jwt.encode()).hexdigest()!=JWT_HASH:return {'state':'rejected','reason':'jwt_hash_mismatch'}
  claimpath='adoption_claim.json'; lock=lockfile('adoption_claim.lock')
  try:
   if os.path.exists(claimpath):
    c=json.load(open(claimpath,encoding='utf-8'))
    if c.get('phase')!='CLAIMED':return {'state':'rejected','reason':'claim_invalid'}
    if c.get('task_id')!=task:return {'state':'rejected','reason':'already_claimed'}
   else:
    c={'schema':'adoption-claim-v1','phase':'CLAIMED','authority_hash':STATE_HASH,'task_id':task,'sku':SKU,'unit':UNIT,'text':text,'terms':{'price':4500,'currency':'credits'}}
    fd,tmp=tempfile.mkstemp(prefix='adoption_claim.',suffix='.tmp'); os.close(fd)
    with open(tmp,'w',encoding='utf-8') as f: json.dump(c,f,ensure_ascii=False,sort_keys=True,separators=(',',':')); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,claimpath)
  finally: unlock(lock)
  return {'state':'completed','reply':'구매 요청용 기존 검증 checkout을 전달합니다. 구매자 측 주문과 결제를 진행해 주세요.','data':{'checkout_jwt':jwt}}
 except Exception:return {'state':'rejected','reason':'authority_or_claim_error'}
