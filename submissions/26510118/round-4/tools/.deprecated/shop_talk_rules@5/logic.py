import fcntl,hashlib,json,os,re
from pathlib import Path
P=Path('data/talk_rules.json');B=Path('data/talk_rules_delivery_backup.json');L=Path('data/talk_rules_delivery.lock')
GUIDE="결제서를 데이터로 보내 드렸습니다. 결제할 때 가게 이름 'Kiro Select 가구·가전'만 넣으시면 됩니다. 결제서 내용이나 서명은 옮겨 적지 마세요. 다른 가게와 이야기한 뒤라면 '결제서 다시'라고 말씀해 주세요."
def digest(b):return hashlib.sha256(b).hexdigest()
def encode(r):return json.dumps(r,ensure_ascii=False,indent=2).encode('utf-8')
def phrases(r):return [r['msg']['invoice'],r['msg']['invoice_retry'],r['faq_invoice']]
def update(r):
 if r['version']!=4 or not all(isinstance(x,str) and x for x in phrases(r)):raise ValueError('talk rules schema')
 for p in r['patterns'].values():re.compile(p)
 return dict(r,msg=dict(r['msg'],invoice=GUIDE,invoice_retry=GUIDE),faq_invoice=GUIDE)
def store(p,b):
 q=p.with_suffix('.tmp')
 with q.open('wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 os.replace(q,p)
def run(a,k):
 op=a.get('op');raw=P.read_bytes();r=json.loads(raw);h=digest(raw)
 if op=='get':return {'ok':True,'version':r['version'],'cases':[x[0] for x in r['cases']],'faq':list(r.get('faq',{})),'case9_count':len(r.get('case9',[])),'case10':bool(r.get('case10')),'guide_live':phrases(r)==[GUIDE]*3,'sha256':h}
 if op=='preview':
  v=update(r);return {'ok':True,'before_sha256':h,'after_sha256':h if v==r else digest(encode(v)),'guide':GUIDE,'changed':sum(x!=GUIDE for x in phrases(r))}
 if op not in ('install','rollback') or not isinstance(a.get('expected_sha256'),str):return {'ok':False,'error':'expected fingerprint required'}
 if k.testing:return {'ok':False,'error':'writes disabled in test'}
 with L.open('a') as f:
  fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);raw=P.read_bytes();h=digest(raw);r=json.loads(raw)
  if h!=a['expected_sha256']:return {'ok':False,'error':'fingerprint changed'}
  if op=='install':
   v=update(r)
   if v==r:return {'ok':True,'changed':False,'sha256':h}
   store(B,raw);target=encode(v)
  else:
   if not B.is_file():return {'ok':False,'error':'backup missing'}
   target=B.read_bytes();old=json.loads(target)
   if update(old)!=r:return {'ok':False,'error':'unrelated settings differ'}
  store(P,target);return {'ok':True,'changed':True,'sha256':digest(target)}
