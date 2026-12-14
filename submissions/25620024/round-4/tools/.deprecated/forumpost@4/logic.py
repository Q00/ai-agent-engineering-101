import json,os,time,httpx,datetime

def posted(key):
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   z=json.loads(l)
   if z.get('type')=='forum_post' and z.get('key')==key:return True
 except:pass
 return False

def run(args,kit):
 text=str(args.get('text','')).strip(); key=str(args.get('key','greeting'))
 if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
 if posted(key):return {'ok':True,'skipped':'already_posted'}
 if args.get('clearance_trial'): return {'ok':False,'error':'unsupported_trial'}
 if key=='hq_regular_20261127':
  try:
   r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status()
   units=r.json().get('units',[]); now=time.time(); reserved=set()
   try:
    for l in open('data/book.jsonl',encoding='utf-8'):
     z=json.loads(l)
     if z.get('type')=='reservation' and z.get('reserved_until',0)>now: reserved.add(str(z.get('unit')))
   except FileNotFoundError: pass
   ok=[]
   for u in units:
    if str(u.get('sku'))!='G159be1f8' or str(u.get('unit')) in reserved or str(u.get('grade','')).upper()!='C': continue
    exp=u.get('expires_at'); ep=None
    if isinstance(exp,(int,float)): ep=float(exp)
    elif exp:
     try: ep=datetime.datetime.fromisoformat(str(exp).replace('Z','+00:00')).timestamp()
     except: pass
    if ep and ep-now>=24*3600: ok.append((ep,u))
   if ok:
    ep,u=min(ok); name=u.get('name','[반찬천국] 취나물'); qty=u.get('quantity') or u.get('pack') or ''
    hours=int((ep-now)//3600); price=u.get('price')
    line=f'{name} {qty} · C등급 · 남은 {hours}시간 · {int(price):,}크레딧' if price is not None else f'{name} {qty} · C등급 · 남은 {hours}시간'
    text=(line+' / '+text)[:240]+text[240:] if len(line+' / '+text)<=2000 else text
  except Exception: pass
 if kit.testing:return {'ok':True,'dry':True,'text':text}
 body={'text':text}
 if args.get('thread'):body['thread']=args['thread']
 r=httpx.post(kit.market.rstrip('/')+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 try:j=r.json()
 except:j={'raw':r.text[:200]}
 if r.status_code!=200:return {'ok':False,'status':r.status_code,'body':j}
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'type':'forum_post','key':key,'text':text,'ts':int(time.time()),'post':j},ensure_ascii=False)+'\n')
 return {'ok':True,'post':j,'text':text}
