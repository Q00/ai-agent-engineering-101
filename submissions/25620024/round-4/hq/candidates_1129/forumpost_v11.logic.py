import json,os,re,time,httpx,datetime

def exp(v):
 if isinstance(v,(int,float)): return float(v)
 try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
 except:return 0

def run(args,kit):
 text=str(args.get('text','')).strip(); key=str(args.get('key','regular'))
 if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
 # 12-01: the exit filter (as words.scrub): a sentence with an internal word does not go on the forum
 bad=re.compile(r"원가|매입가|도매가|마진|상한선|상한가|단가\s*상한|매입\s*상한|bnet|policy|handbook|hq/|tools/|점장|Codex|Claude|골든",re.I)
 text='\n'.join(' '.join(s for s in re.split(r'(?<=[.!?])\s+',ln) if not bad.search(s)) for ln in text.split('\n')).strip()
 if not text:return {'ok':False,'error':'only_internal_words'}
 # Only accept a lead when the lead explicitly names the same discounted food,
 # C grade, and an expiry window; never infer acceptance from a generic request.
 if not args.get('thread'):
  now=time.time(); candidates=args.get('lead_candidates',[])
  try:
   inv=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json().get('units',[])
  except: inv=[]
  sale=[]
  for u in inv:
   if str(u.get('grade','')).upper()!='C': continue
   e=exp(u.get('expires_at'))
   if e<=now or e-now>86400: continue
   n=str(u.get('name',''))
   if any(w in n for w in ('나물','반찬','김치','곡물','식품','계란','쌀')): sale.append((n,e))
  chosen=None
  for c in candidates:
   if not isinstance(c,dict) or not c.get('accepted'): continue
   cn=str(c.get('customer','')).strip(); item=str(c.get('item','')).strip()
   if not cn or not item or str(c.get('grade','')).upper()!='C': continue
   for n,e in sale:
    if item in n and (c.get('hours') is None or abs(float(c.get('hours'))-(e-now)/3600)<=1):
     chosen=cn;break
   if chosen:break
  if chosen:text=chosen+'님, '+text
 if kit.testing:return {'ok':True,'dry':True,'text':text,'key':key}
 body={'text':text}
 if args.get('thread'):body['thread']=args['thread']
 r=httpx.post(kit.market.rstrip('/')+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 try:j=r.json()
 except:j={'raw':r.text[:200]}
 if r.status_code==429:return {'ok':False,'status':429,'body':j,'wait':j.get('wait',5)}
 if r.status_code!=200:return {'ok':False,'status':r.status_code,'body':j}
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'type':'forum_post','key':key,'text':text,'ts':int(time.time()),'post':j},ensure_ascii=False)+'\n')
 return {'ok':True,'post':j,'text':text}