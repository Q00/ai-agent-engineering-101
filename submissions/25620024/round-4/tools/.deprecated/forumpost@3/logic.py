import json,os,time,httpx,datetime

def posted(key):
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   z=json.loads(l)
   if z.get('type')=='forum_post' and z.get('key')==key:return True
 except:pass
 return False

def clearance(inv,used,now):
 g={'__builtins__':__builtins__}
 exec(compile(open('tools/shelf/logic.py',encoding='utf-8').read(),'shelf','exec'),g)
 lines=g['shelf'](inv,used,now); by={str(u.get('unit')):u for u in inv}; candidates=[]
 for ln in lines:
  for u in ln.get('units',[]):
   raw=by.get(str(u.get('unit'))); ep=g['exp_epoch'](raw.get('expires_at')) if raw else None
   if ep is not None and 2*3600<=ep-now<=6*3600 and u.get('clear'):
    candidates.append((ep,ln,u))
 if not candidates:return None
 ep,ln,u=min(candidates,key=lambda x:x[0]); end=datetime.datetime.fromtimestamp(ep,datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
 return f'기한 임박 떨이 · {ln["name"]} · 인증 {ln["grade"]}등급 · 소비기한 종료 {end} · {u["price"]:,}크레딧. 오늘 바로 드실 분께 권합니다. 재고와 가격은 문의 시 다시 확인해 주세요.'

def run(args,kit):
 text=str(args.get('text','')).strip(); key=str(args.get('key','greeting')); trial=args.get('clearance_trial')
 if not trial and (not text or len(text)>2000):return {'ok':False,'error':'bad_text'}
 if trial:key='hq_clearance_trial_20261126'
 if posted(key):return {'ok':True,'skipped':'already_posted'}
 if trial:
  if kit.testing:return {'ok':True,'dry':True}
  try:
   r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); inv=r.json()['units']; now=time.time(); used=set()
   try:
    for l in open('data/book.jsonl',encoding='utf-8'):
     z=json.loads(l)
     if z.get('type')=='reservation' and z.get('reserved_until',0)>now:used.add(str(z.get('unit')))
   except FileNotFoundError:pass
   text=clearance(inv-used if False else inv,used,now)
   if not text:return {'ok':False,'error':'no_eligible_stock'}
  except Exception as e:return {'ok':False,'error':'inventory_or_ledger_unavailable','detail':str(e)[:200]}
 if kit.testing:return {'ok':True,'dry':True}
 body={'text':text}
 if args.get('thread'):body['thread']=args['thread']
 r=httpx.post(kit.market.rstrip('/')+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 try:j=r.json()
 except:j={'raw':r.text[:200]}
 if r.status_code!=200:return {'ok':False,'status':r.status_code,'body':j}
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'type':'forum_post','key':key,'text':text,'ts':int(time.time()),'post':j},ensure_ascii=False)+'\n')
 return {'ok':True,'post':j,'text':text}
