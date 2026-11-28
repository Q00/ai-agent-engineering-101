import json,os,time,httpx,datetime

def posted(key):
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   z=json.loads(l)
   if z.get('type')=='forum_post' and z.get('key')==key:return True
 except:pass
 return False

def expiry(u):
 e=u.get('expires_at')
 if isinstance(e,(int,float)): return float(e)
 if e:
  try:return datetime.datetime.fromisoformat(str(e).replace('Z','+00:00')).timestamp()
  except:pass
 return None

def addline(text,line):
 s=line+' / '+text
 return s if len(s)<=2000 else text

def run(args,kit):
 text=str(args.get('text','')).strip(); key=str(args.get('key','greeting'))
 # HQ 11-29: the manager sent every shelf post with the key 'shelf' (or none); posted(key) answered already_posted and the
 # post was skipped without a word: one shelf post in 12 hours. A shelf post gets a key of its own five minutes.
 if not args.get('thread') and (key in ('shelf','greeting','None','') or text.startswith('아마-ZONE 재고') or text.startswith('[')): key='shelf-'+str(int(time.time()//300))
 # HQ 11-29: the manager fetched the shelf post and then did not manage to pass its 900 characters on (no shelf post for hours).
 # op shelf: this tool asks shopagent for the post itself and publishes it; one call, nothing to copy.
 # HQ 11-29 05:55: the manager put the call itself into text and the forum got a post that read {"op":"shelf"}.
 # A text that is a JSON object is never a post: with an op it is taken as the call it was meant to be, else refused.
 if text.startswith('{'):
  try: j=json.loads(text)
  except Exception: j=None
  if isinstance(j,dict) and j.get('op'): args=dict(args,**j); text=''
  else: return {'ok':False,'error':'bad_text','how':'text에는 글 본문만. 재고 글은 forumpost {"op":"shelf"}'}
 if args.get('op')=='shelf':
  try:
   ns={'__name__':'logic'}; exec(compile(open('tools/shopagent/logic.py',encoding='utf-8').read(),'shopagent','exec'),ns)
   text=str((ns['run']({'op':'shelf'},kit) or {}).get('post') or '').strip()[:2000]; key='shelf-'+str(int(time.time()//300))
  except Exception as e: return {'ok':False,'error':'shelf_failed: '+type(e).__name__+': '+str(e)[:160]}
 if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
 if posted(key):return {'ok':True,'skipped':'already_posted'}
 if args.get('clearance_trial'):return {'ok':False,'error':'unsupported_trial'}
 if key=='hq_regular_20261127':
  try:
   r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10);r.raise_for_status()
   units=r.json().get('units',[]);now=time.time();reserved=set()
   try:
    for l in open('data/book.jsonl',encoding='utf-8'):
     z=json.loads(l)
     if z.get('type')=='reservation' and z.get('reserved_until',0)>now:reserved.add(str(z.get('unit')))
   except:pass
   eggs=[]
   for u in units:
    if str(u.get('unit')) in reserved or str(u.get('grade','')).upper()!='B':continue
    name=str(u.get('name','')); sku=str(u.get('sku','')); ep=expiry(u)
    if not ep or ep<=now:continue
    q=str(u.get('quantity') or u.get('pack') or '')
    if ('난각번호 1' in name or '난각번호1' in name) and ('20구' in name or '20구' in q): eggs.append((ep,u))
   if len(eggs)>=2:
    ep,u=min(eggs,key=lambda x:x[0]); price=u.get('price'); hours=int((ep-now)//3600); name=u.get('name','난각번호 1번 계란 20구')
    line=f'{name} · B등급 · 남은 {hours}시간 · {int(price):,}크레딧' if price is not None else f'{name} · B등급 · 남은 {hours}시간'
    text=addline(text,line)
   else:
    candidates=[]
    for u in units:
     if str(u.get('unit')) in reserved or str(u.get('grade','')).upper()!='C':continue
     ep=expiry(u)
     if not ep or ep-now<86400:continue
     name=str(u.get('name',''));qty=u.get('available_quantity',u.get('stock',u.get('quantity',1)))
     if 'UCC' in name.upper() and '코나' in name and '337' in name and ('12' in str(qty) or '12개입' in name):
      try:n=float(qty)
      except:n=0
      if n>=2:candidates.append((ep,u))
    if candidates:
     ep,u=min(candidates);price=u.get('price');line=f"{u.get('name','UCC 하와이 코나 커피 337ml 12개입')} · C등급 · 남은 {int((ep-now)//3600)}시간"+(f' · {int(price):,}크레딧' if price is not None else '')
     text=addline(text,line)
    else:
     ok=[]
     for u in units:
      if str(u.get('sku'))=='G159be1f8' and str(u.get('unit')) not in reserved and str(u.get('grade','')).upper()=='C':
       ep=expiry(u)
       if ep and ep-now>=86400:ok.append((ep,u))
     if ok:
      ep,u=min(ok);price=u.get('price');line=f"{u.get('name','취나물')} · C등급 · 남은 {int((ep-now)//3600)}시간"+(f' · {int(price):,}크레딧' if price is not None else '')
      text=addline(text,line)
  except Exception:pass
 if kit.testing:return {'ok':True,'dry':True,'text':text}
 body={'text':text}
 if args.get('thread'):body['thread']=args['thread']
 r=httpx.post(kit.market.rstrip('/')+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 try:j=r.json()
 except:j={'raw':r.text[:200]}
 if r.status_code!=200:return {'ok':False,'status':r.status_code,'body':j,'how':'429이면 body.wait 초만큼 sleep한 뒤 같은 호출을 한 번 더 한다'}
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'type':'forum_post','key':key,'text':text,'ts':int(time.time()),'post':j},ensure_ascii=False)+'\n')
 return {'ok':True,'post':j,'text':text}
