import fcntl,hashlib,json,os,re
from copy import deepcopy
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
def verify_delivery(r):
 src=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(src,'<local-response>','exec'),g)
 p=g['load']('policy');t=1795831609
 u=dict(sku='G84e88e11',unit='guide-fixture',name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443821,supplied_at=t-10,grade='A')
 def scenario(rules):
  rules=deepcopy(rules);rules['faq']['guide_fixture']=['fixturefaq','FAQ 기준 문장.'];units=[u];signs=[];locks={};mem={}
  def read(c,path,**kw):
   if path=='inventory':return {'units':units,'restock':{'open':True}}
   if path=='catalog':return {'items':units}
   if path=='shops':return {'shops':[]}
   raise AssertionError(path)
  class K:
   def token(self,*a):return 'mock-role'
   def sign_jwt(self,v,*a):signs.append(deepcopy(v));return 'mock.checkout.'+v['task']
  g.update(read=read,add=lambda *a,**kw:None,save=lambda *a:None,verify=lambda c,k,j,v:j=='mock.checkout.'+v['task'])
  def call(s,key='fixture'):
   return g['decide'](None,K(),rules,p,mem.setdefault(key,{}),locks,t,('ask','건조기',None,False),set(),'fixture',key,s)
  new=call('건조기 결제서 보내 주세요.');state=deepcopy(locks);retry=call('결제서 다시 보내 주세요.');faq=call('fixturefaq 결제서 다시 보내 주세요.');preserved=state==locks;units.clear();missing=call('건조기 결제서 보내 주세요.','other')
  return new,retry,faq,missing,signs,preserved
 a,b,c,d,s,l=scenario(update(r));old=scenario(r);j=a.get('data',{}).get('checkout_jwt')
 def reply(v):return v.get('reply','')
 def good(v):return bool(j and v.get('data',{}).get('checkout_jwt')==j and reply(v).count(GUIDE)==1 and j not in reply(v))
 shape=lambda v:{k:x for k,x in v.items() if k!='task'}
 checks=dict(fresh=good(a),retry=good(b),faq=good(c) and 'FAQ 기준 문장.' in reply(c) and 'FAQ 기준 문장.' not in reply(b),unissued=d==old[3] and not d.get('data') and GUIDE not in reply(d),original_preserved=l and len(s)==1,unchanged_payload=len(s)==len(old[4])==1 and shape(s[0])==shape(old[4][0]),base_signs=len(old[4]),trial_signs=len(s))
 return {'ok':all(checks.values()),'response_sha256':digest(src),'rules_sha256':digest(encode(update(r))),'checks':checks}
def run(a,k):
 op=a.get('op');raw=P.read_bytes();r=json.loads(raw);h=digest(raw)
 if op=='get':return {'ok':True,'version':r['version'],'cases':[x[0] for x in r['cases']],'faq':list(r.get('faq',{})),'case9_count':len(r.get('case9',[])),'case10':bool(r.get('case10')),'guide_live':phrases(r)==[GUIDE]*3,'sha256':h}
 if op=='verify':return dict(verify_delivery(r),before_sha256=h)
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
   check=verify_delivery(r)
   if not check['ok']:return {'ok':False,'error':'delivery regression','checks':check['checks']}
   store(B,raw);target=encode(v)
  else:
   if not B.is_file():return {'ok':False,'error':'backup missing'}
   target=B.read_bytes();old=json.loads(target)
   if update(old)!=r:return {'ok':False,'error':'unrelated settings differ'}
  store(P,target);return {'ok':True,'changed':True,'sha256':digest(target)}
