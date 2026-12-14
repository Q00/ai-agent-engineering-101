import json,re,time,httpx

def current(kit):
 now=time.time()
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 r.raise_for_status(); inv=r.json()['units']
 if not isinstance(inv,list): raise ValueError('inventory')
 used=set()
 try:
  with open('data/book.jsonl',encoding='utf-8') as f:
   for line in f:
    z=json.loads(line)
    if z.get('type')=='reservation' and float(z.get('reserved_until',0))>now: used.add(str(z.get('unit')))
 except FileNotFoundError: pass
 ns={};exec(compile(open('tools/shelf/logic.py',encoding='utf-8').read(),'shelf','exec'),ns)
 return ns['shelf'](inv,used,now)

def amend(text,rows):
 found=[]
 for r in rows:
  if not isinstance(r,dict): continue
  name=str(r.get('name','')); compact=re.sub(r'\s+','',name).lower()
  if '새청무' not in compact or '쌀' not in compact or '5kg' not in compact: continue
  grade=str(r.get('grade','')).upper(); price=r.get('price'); count=r.get('count')
  if grade not in ('A','B') or type(price)!=int or price<=0 or type(count)!=int or count<=0: continue
  if '\n' in name or len(name)>100: continue
  found.append((name,grade,count,price))
 if not found: return text
 names={x[0] for x in found}
 if len(names)!=1 or len({x[1] for x in found})!=len(found): return text
 found.sort(key=lambda x:x[1])
 lead='[아마-ZONE] '+found[0][0]+' · '+', '.join(g+'등급 '+str(n)+'개 '+format(p,',')+'크레딧' for _,g,n,p in found)
 if len(lead)>239: return text
 lines=text.split('\n'); first=lines[0]
 parts=re.split(r'(?=\d+\)\s*)',first)
 parts=[p for p in parts if not ('새청무' in p and '쌀' in p)]
 remainder=''.join(parts).strip()
 if remainder=='[아마-ZONE]': remainder=''
 lines[0]=remainder
 return lead+'\n'+'\n'.join(lines).lstrip('\n')

def run(args,kit):
 a=dict(args)
 if not a.get('thread'):
  try: a['text']=amend(str(a.get('text','')),current(kit))
  except Exception: pass
 ns={};exec(compile(open('tools/forumpost/logic.py',encoding='utf-8').read(),'forumpost','exec'),ns)
 return ns['run'](a,kit)
