import os,json,time,datetime,httpx
P='forum_pilot_state.json'; L=P+'.lock'; S='kimchi_checkout_state_v1.json'; SKU='G02f9f99c'
TEXT='살림맞춤(kimchyoungman)에서 한상궁김치 총각김치 2kg 1개를 안내합니다. 현재 등급 C, 가격 14,500 credits(14.5 tOKRW), 소비기한 2026-11-27 15:38:15 KST. 별도 수수료가 있을 수 있으며 보증은 없습니다. https://reconstruction-hundreds-nicholas-pickup.trycloudflare.com 매입 기록 seq 6876은 판매나 후기가 아닙니다.'
def persist(x):
 with open(P+'.tmp','w',encoding='utf-8') as f:
  json.dump(x,f,ensure_ascii=False,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace(P+'.tmp',P)
 fd=os.open('.',os.O_RDONLY)
 try:os.fsync(fd)
 finally:os.close(fd)
def check_post(k,st):
 try:
  r=httpx.get(k.market+'/api/forum',params={'limit':100},timeout=10);r.raise_for_status();items=r.json()
  if not isinstance(items,list):return {'status':'unknown','reason':'invalid_forum_response'}
  ident=st.get('post_id'); matches=[p for p in items if isinstance(p,dict) and p.get('id')==ident and p.get('author')==k.name and p.get('text')==TEXT and p.get('refs')==[6876]] if ident is not None else []
  return {'status':'confirmed' if len(matches)==1 else 'unknown','post_id':ident,'readback':len(matches)==1}
 except Exception:return {'status':'unknown','post_id':st.get('post_id'),'readback':False}
def eligible(inv,cat,now):
 if not isinstance(inv,dict) or not isinstance(cat,list):return False
 units=[x for x in inv.get('units',[]) if isinstance(x,dict) and x.get('sku')==SKU]
 items=[x for x in cat if isinstance(x,dict) and x.get('sku')==SKU]
 if len(units)!=1 or len(items)!=1:return False
 u,p=units[0],items[0]
 return u.get('unit')=='u-e5500db82f4b' and u.get('grade')=='C' and u.get('kind')=='food' and u.get('expires_at')==1795761495 and u['expires_at']>now and p.get('list_price')==14500 and p.get('kind')=='food' and '총각김치' in p.get('name','')
def run(args,k):
 if k.testing:return {'testing':True}
 try:fd=os.open(L,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 except FileExistsError:return {'status':'unknown','reason':'locked'}
 try:
  if os.path.exists(P):
   try:
    with open(P,encoding='utf-8') as f:st=json.load(f)
    if not isinstance(st,dict) or st.get('schema')!='forum-kimchi-pilot-v1':return {'status':'unknown','reason':'invalid_existing_state'}
    return check_post(k,st)
   except Exception:return {'status':'unknown','reason':'invalid_existing_state'}
  if os.path.exists(S+'.lock'):return {'status':'abstained','reason':'checkout_locked'}
  if os.path.exists(S):
   try:
    with open(S,encoding='utf-8') as f:state=json.load(f)
    if state.get('schema')!='kimchi-checkout-v1' or not isinstance(state.get('reservations'),dict) or state['reservations']:return {'status':'abstained','reason':'reserved_or_invalid'}
   except Exception:return {'status':'abstained','reason':'invalid_checkout_state'}
  h={'authorization':'Bearer '+k.token('shop')}
  inv=httpx.get(k.market+'/api/inventory',headers=h,timeout=10);cat=httpx.get(k.market+'/api/catalog',timeout=10)
  inv.raise_for_status();cat.raise_for_status()
  if not eligible(inv.json(),cat.json(),time.time()):return {'status':'abstained','reason':'inventory_mismatch'}
  if os.path.exists(S+'.lock') or os.path.exists(S):return {'status':'abstained','reason':'checkout_changed'}
  st={'schema':'forum-kimchi-pilot-v1','state':'INTENT','text':TEXT,'refs':[6876]};persist(st)
  try:
   r=httpx.post(k.market+'/api/forum',headers=h,json={'text':TEXT,'refs':[6876]},timeout=10)
   if r.status_code!=200:return {'status':'unknown','reason':'post_response','http_status':r.status_code}
   d=r.json();post=d.get('post') if isinstance(d,dict) else None
   if not isinstance(post,dict) or type(post.get('id')) is not int:return {'status':'unknown','reason':'missing_post_id'}
   st.update({'state':'POSTED','post_id':post['id']});persist(st)
   return check_post(k,st)
  except Exception:return {'status':'unknown','reason':'post_or_persist_error'}
 except Exception:return {'status':'unknown','reason':'precheck_error'}
 finally:
  try:os.unlink(L)
  except OSError:pass
