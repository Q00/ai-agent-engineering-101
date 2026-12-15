import os,json,time,math,hashlib,re,datetime
import httpx
P='forum_engagement_state.json'
CAM='forum-engagement-20261125-v1'
def audited():
 try:
  with open('forum_engagement_audit.json',encoding='utf8') as f: a=json.load(f)
  with open('tools/forum_engagement/logic.py','rb') as f: h=hashlib.sha256(f.read()).hexdigest()
  return a.get('logic_sha256')==h
 except Exception: return False
def run(args,kit):
 global P
 if kit.testing and P=='forum_engagement_state.json': return {'status':'test_guard'}
 lock=P+'.lock'; fd=None
 try:
  try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
  except FileExistsError:
   if time.time()-os.stat(lock).st_mtime<=600: return {'status':'hold','reason':'busy'}
   os.unlink(lock); fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
  os.close(fd); fd=None
  def pairs(p):
   d={}
   for k,v in p:
    if k in d: raise ValueError('duplicate key')
    d[k]=v
   return d
  if os.path.exists(P):
   with open(P,encoding='utf8') as f: s=json.load(f,object_pairs_hook=pairs)
   if not isinstance(s,dict) or s.get('schema')!='forum-engagement-v1' or s.get('campaign')!=CAM or not isinstance(s.get('cursor'),int) or not isinstance(s.get('buyers'),list) or not isinstance(s.get('attempts'),list) or not isinstance(s.get('decisions'),list): raise ValueError('bad state')
  else: s={'schema':'forum-engagement-v1','campaign':CAM,'baseline':None,'cursor':0,'buyers':[],'attempts':[],'decisions':[]}
  def save():
   with open(P+'.tmp','w',encoding='utf8') as f:
    json.dump(s,f,ensure_ascii=False,sort_keys=True,separators=(',',':')); f.flush(); os.fsync(f.fileno())
   os.replace(P+'.tmp',P)
   if os.name!='nt':
    d=os.open('.',os.O_RDONLY)
    try: os.fsync(d)
    finally: os.close(d)
  base=kit.market.rstrip('/'); headers={'authorization':'Bearer '+kit.token('shop')}
  def get(path,params=None,auth=False):
   r=httpx.get(base+path,params=params,headers=headers if auth else {},timeout=30); r.raise_for_status(); return r.json()
  def refs(x):
   if not isinstance(x,list): return None
   return [v.get('seq') if isinstance(v,dict) else v for v in x]
  def matches(p,a):
   return isinstance(p,dict) and p.get('owner')==kit.name and p.get('role')=='shop' and p.get('text')==a['text'] and p.get('thread')==a['thread'] and refs(p.get('refs'))==a['refs']
  for a in s['attempts']:
   if a.get('status') in ('POST_ATTEMPT','UNKNOWN','UNVERIFIED'):
    try:
     rows=get('/api/forum',{'since':a['cursor_before'],'limit':100,'role':'shop'})
     found=[p for p in rows if matches(p,a) and isinstance(p.get('id'),int)]
     if len(found)==1: a['status']='POSTED'; a['post_id']=found[0]['id']; save()
    except Exception: pass
  now=int(time.time())
  def facts():
   if os.path.exists('kimchi_checkout_state_v1.json.lock'): raise ValueError('reservation lock')
   if os.path.exists('kimchi_checkout_state_v1.json'):
    with open('kimchi_checkout_state_v1.json',encoding='utf8') as f: journal=json.load(f,object_pairs_hook=pairs)
    if not isinstance(journal,dict): raise ValueError('bad journal')
    # Any existing journal is conservatively held unless independently reviewed.
    raise ValueError('reservation state requires review')
   inv=get('/api/inventory',auth=True); cat=get('/api/catalog')
   units=inv.get('units') if isinstance(inv,dict) else None
   if not isinstance(units,list) or not isinstance(cat,list): raise ValueError('bad inventory')
   us=[x for x in units if x.get('unit')=='u-e5500db82f4b']; cs=[x for x in cat if x.get('sku')=='G02f9f99c']
   if len(us)!=1 or len(cs)!=1: raise ValueError('unit/catalog mismatch')
   u=us[0]; c=cs[0]; exp=u.get('expires_at'); price=c.get('list_price'); grade=u.get('grade')
   if u.get('sku')!='G02f9f99c' or u.get('kind')!='food' or isinstance(exp,bool) or not isinstance(exp,(int,float)) or not math.isfinite(exp) or exp!=1795761495 or exp<=now or not isinstance(grade,str) or not re.fullmatch('[A-Z]',grade) or type(price)!=int or price<=0 or not isinstance(c.get('name'),str) or not c['name']: raise ValueError('invalid facts')
   return {'name':c['name'],'sku':u['sku'],'unit':u['unit'],'grade':grade,'price':price,'expires_at':exp}
  attempts=s['attempts']; pending=[a for a in attempts if a.get('status') in ('POST_ATTEMPT','UNKNOWN','UNVERIFIED')]
  recent=[a for a in attempts if a.get('ts',0)>now-86400]; last=max([a.get('ts',0) for a in attempts] or [0]); ads=[a for a in attempts if a.get('kind')=='ad']; lastad=max([a.get('ts',0) for a in ads] or [0]); nextok=max(last+900,lastad+7200)
  quota={'attempts_24h':len(recent),'next_ok_at':nextok,'ad_ok':len(recent)<8 and now>=nextok and not pending}
  mode=args.get('mode')
  if mode=='scan':
   rows=get('/api/forum',{'since':s['cursor'],'limit':100,'role':'buyer'})
   if not isinstance(rows,list) or any(not isinstance(x,dict) or type(x.get('id'))!=int for x in rows) or len({x['id'] for x in rows})!=len(rows): raise ValueError('bad forum page')
   first=s['baseline'] is None
   if first: s['baseline']={'cursor':max([x['id'] for x in rows] or [s['cursor']]),'ts':now,'count':len(rows)}
   fresh=[{'id':x['id'],'author':x.get('author'),'ts':x.get('ts'),'thread':x.get('thread'),'text':str(x.get('text',''))[:300]} for x in rows if x['id']>s['cursor']]
   s['cursor']=max([x['id'] for x in rows] or [s['cursor']]); byid={x['id']:x for x in s['buyers']+fresh}; s['buyers']=sorted(byid.values(),key=lambda x:x['id'])[-60:]; save()
   try: fact=facts()
   except Exception as e: fact={'unavailable':str(e)}
   tried={a.get('thread') for a in attempts if a.get('thread') is not None}
   opened=[b for b in s['buyers'] if isinstance(b.get('ts'),(int,float)) and b['ts']>=now-86400 and b['id'] not in tried]
   return {'status':'ok','baseline':s['baseline'],'coverage_gap':len(rows)==100,'new_buyer_posts':fresh,'open_threads':opened,'facts':fact,'quota':quota,'pending':len(pending)}
  if mode=='abstain':
   ids=args.get('post_ids'); reason=args.get('reason')
   if not isinstance(ids,list) or any(type(i)!=int for i in ids) or not isinstance(reason,str) or not reason: return {'status':'hold','reason':'invalid abstention'}
   s['decisions']=(s['decisions']+[{'ts':now,'post_ids':ids,'reason':reason[:300]}])[-80:]; save(); return {'status':'abstained'}
  if mode!='post': return {'status':'hold','reason':'invalid mode'}
  if pending or not audited() or len(recent)>=8 or now<last+900: return {'status':'hold','reason':'audit pending or quota'}
  f=facts(); thread=args.get('thread'); lead=args.get('lead'); quote=args.get('quote'); reason=args.get('reason')
  if not isinstance(lead,str) or not 10<=len(lead)<=200 or '\n' in lead or '\r' in lead or re.search(r'\d|https?://|www\.|최저|할인|특가|무료|보장|후기|리뷰|인기|세일|쿠폰',lead,re.I) or not isinstance(reason,str) or not reason: return {'status':'hold','reason':'invalid lead'}
  if thread is None:
   if now<lastad+7200 or any(a.get('lead')==lead for a in ads): return {'status':'hold','reason':'ad quota'}
   kind='ad'; rr=[6876]
  else:
   buyer=next((b for b in s['buyers'] if b['id']==thread),None)
   if type(thread)!=int or not buyer or buyer.get('author')==kit.name or any(a.get('thread')==thread for a in attempts) or not isinstance(quote,str) or not 4<=len(quote)<=120 or quote not in buyer['text']: return {'status':'hold','reason':'invalid thread'}
   kind='reply'; rr=[]
  expiry=datetime.datetime.fromtimestamp(f['expires_at'],datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST')
  text=lead+'\n'+f"{f['name']} | {f['sku']} | 1개 | {f['grade']}등급 | {f['price']:,} credits | 유통기한 {expiry} | 보증 없음, 별도 수수료가 있을 수 있음 | {kit.shop_url}"
  if kind=='ad': text+='\n매입 기록 seq 6876은 판매나 후기가 아닙니다'
  if any(a.get('text')==text for a in attempts): return {'status':'hold','reason':'duplicate'}
  a={'ts':now,'kind':kind,'thread':thread,'text':text,'refs':rr,'lead':lead,'quote':quote,'reason':reason,'status':'POST_ATTEMPT','cursor_before':s['cursor']}; attempts.append(a); save()
  try:
   r=httpx.post(base+'/api/forum',json={'text':text,'thread':thread,'refs':rr},headers=headers,timeout=30)
   if 400<=r.status_code<500: a['status']='REJECTED'
   elif 200<=r.status_code<300:
    body=r.json(); post=body.get('post',body) if isinstance(body,dict) else None
    if not isinstance(post,dict) or type(post.get('id'))!=int: a['status']='UNKNOWN'
    else:
     a['post_id']=post['id']; a['status']='UNVERIFIED'
     try:
      rows=get('/api/forum',{'since':post['id']-1,'limit':100,'role':'shop'})
      if any(p.get('id')==post['id'] and matches(p,a) for p in rows): a['status']='POSTED'
     except Exception: pass
   else: a['status']='UNKNOWN'
  except Exception: a['status']='UNKNOWN'
  save(); return {'status':a['status'],'post_id':a.get('post_id')}
 except Exception as e: return {'status':'hold','reason':str(e)[:200]}
 finally:
  if fd is not None: os.close(fd)
  try:
   if os.path.exists(lock) and fd is None: os.unlink(lock)
  except Exception: pass
