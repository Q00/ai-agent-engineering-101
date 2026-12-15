import os,json,time,hashlib,httpx,math
P='forum_pilot_attempt_v2.json'; OLD='forum_pilot_state.json'; S='kimchi_checkout_state_v1.json'; UNIT='u-e5500db82f4b'; SKU='G02f9f99c'; SHA='db35b664058446faae9632f16ca636d900cd7ac6581e43a41e14ae5af232c973'; CAM='forum-kimchi-pilot-20261125-v1'
TEXT='살림맞춤(kimchyoungman)에서 한상궁김치 총각김치 2kg 1개를 안내합니다. 현재 등급 C, 가격 14,500 credits(14.5 tOKRW), 소비기한 2026-11-27 15:38:15 KST. 별도 수수료가 있을 수 있으며 보증은 없습니다. https://reconstruction-hundreds-nicholas-pickup.trycloudflare.com 매입 기록 seq 6876은 판매나 후기가 아닙니다.'
def unique(pairs):
 d={}
 for k,v in pairs:
  if k in d: raise ValueError('duplicate key')
  d[k]=v
 return d
def load(path):
 with open(path,encoding='utf8') as f:return json.load(f,object_pairs_hook=unique)
def persist(x):
 with open(P+'.tmp','w',encoding='utf8') as f:
  json.dump(x,f,ensure_ascii=False,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(P+'.tmp',P)
 if os.name!='nt':
  fd=os.open('.',os.O_RDONLY)
  try:os.fsync(fd)
  finally:os.close(fd)
def scan(k):
 since=0;seen={};matches=[]
 for _ in range(80):
  r=httpx.get(k.market+'/api/forum',params={'since':since,'limit':100},timeout=10);r.raise_for_status();page=r.json()
  if not isinstance(page,list) or len(page)>100:raise ValueError('invalid page')
  if not page:return matches
  ids=[]
  for p in page:
   if not isinstance(p,dict) or type(p.get('id')) is not int or p['id']<=since:raise ValueError('invalid page id')
   i=p['id'];ids.append(i)
   if i in seen and seen[i]!=p:raise ValueError('conflicting id')
   if i not in seen:
    seen[i]=p
    if p.get('owner')=='kimchyoungman' and p.get('role')=='shop' and p.get('text')==TEXT and p.get('refs')==[6876]:matches.append(i)
  nxt=max(ids)
  if nxt<=since:raise ValueError('no progress')
  since=nxt
 raise ValueError('page limit')
def reservation_ok():
 if os.path.exists(S+'.lock'):return False
 if not os.path.exists(S):return True
 x=load(S)
 if not isinstance(x,dict) or x.get('schema')!='kimchi-checkout-v1' or not isinstance(x.get('reservations'),dict):return False
 for v in x['reservations'].values():
  if not isinstance(v,dict) or not isinstance(v.get('unit'),str) or not v['unit']:return False
  if v['unit']==UNIT:return False
 return True
def valid_inventory(inv,cat):
 if not isinstance(inv,dict) or not isinstance(inv.get('units'),list) or not isinstance(cat,list):return False
 us=[u for u in inv['units'] if isinstance(u,dict) and u.get('unit')==UNIT]; ps=[p for p in cat if isinstance(p,dict) and p.get('sku')==SKU]
 if len(us)!=1 or len(ps)!=1:return False
 u,p=us[0],ps[0]; exp=u.get('expires_at')
 return u.get('sku')==SKU and u.get('grade')=='C' and u.get('kind')=='food' and type(exp) in (int,float) and math.isfinite(exp) and exp==1795761495 and exp>time.time() and type(p.get('list_price')) is int and p['list_price']==14500 and p.get('kind')=='food' and '총각김치' in p.get('name','')
def run(args,k):
 if k.testing:return {'testing':True}
 try:fd=os.open(P+'.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 except OSError:return {'status':'hold','reason':'lock'}
 try:
  with open(OLD,'rb') as f:digest=hashlib.sha256(f.read()).hexdigest()
  if digest!=SHA:return {'status':'hold','reason':'v1_hash'}
  if os.path.exists(P):
   try:st=load(P)
   except Exception:st=None
   matches=scan(k)
   if not isinstance(st,dict) or st.get('state')!='POSTED' or st.get('campaign')!=CAM or st.get('v1_state_sha')!=SHA or st.get('text')!=TEXT or st.get('refs')!=[6876] or type(st.get('post_id')) is not int:return {'status':'hold','reason':'existing_attempt','matches':len(matches)}
   ok=len(matches)==1 and matches[0]==st['post_id']
   return {'status':'confirmed' if ok else 'hold','post_id':st['post_id'],'readback':ok}
  if not reservation_ok():return {'status':'hold','reason':'reservation'}
  headers={'authorization':'Bearer '+k.token('shop')}
  i=httpx.get(k.market+'/api/inventory',headers=headers,timeout=10);i.raise_for_status()
  c=httpx.get(k.market+'/api/catalog',timeout=10);c.raise_for_status()
  if not valid_inventory(i.json(),c.json()):return {'status':'hold','reason':'inventory'}
  matches=scan(k)
  if len(matches)>1:return {'status':'hold','reason':'duplicate_posts'}
  st={'state':'POST_ATTEMPT','campaign':CAM,'v1_state_sha':SHA,'text':TEXT,'refs':[6876]}
  if len(matches)==1:
   st.update(state='POSTED',post_id=matches[0]);persist(st)
   return {'status':'confirmed','post_id':matches[0],'readback':True}
  if not reservation_ok():return {'status':'hold','reason':'reservation_changed'}
  persist(st)
  try:
   r=httpx.post(k.market+'/api/forum',headers=headers,json={'text':TEXT,'refs':[6876]},timeout=10)
   if r.status_code!=200:return {'status':'hold','reason':'post_unknown'}
   d=r.json();post=d.get('post') if isinstance(d,dict) else None
   if not isinstance(post,dict) or type(post.get('id')) is not int:return {'status':'hold','reason':'post_unknown'}
   st.update(state='POSTED',post_id=post['id']);persist(st)
   matches=scan(k);ok=len(matches)==1 and matches[0]==post['id']
   return {'status':'confirmed' if ok else 'hold','post_id':post['id'],'readback':ok}
  except Exception:return {'status':'hold','reason':'post_or_readback_unknown'}
 except Exception:return {'status':'hold','reason':'precheck_or_persist_error'}
 finally:
  try:os.unlink(P+'.lock')
  except OSError:pass
