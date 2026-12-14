import json,re,time,httpx

def amend(text, rows):
 if '취나물' not in text[:240]: return text
 choices=[]
 for r in rows:
  if not isinstance(r,dict) or '취나물' not in str(r.get('name','')): continue
  g=str(r.get('grade','')).upper(); p=r.get('price')
  if g in ('A','B','C') and isinstance(p,(int,float)) and not isinstance(p,bool) and p>0:
   choices.append((g,int(p)))
 choices.sort(key=lambda x:('ABC'.index(x[0]),x[1]))
 offer=('취나물 '+choices[0][0]+'등급 '+format(choices[0][1],',')+'크레딧') if choices else ''
 lines=[]
 for line in text.split('\n'):
  if '취나물' not in line: lines.append(line); continue
  # Numbered offers are independent; retain adjacent items and their numbering.
  parts=re.split(r'(?=\d+\)\s*)',line)
  out=[]
  for part in parts:
   if '취나물' not in part: out.append(part); continue
   m=re.match(r'(\d+\)\s*)',part)
   if offer: out.append((m.group(1) if m else '')+offer+' ')
  line=''.join(out).strip()
  if line: lines.append(line)
 return '\n'.join(lines)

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

def run(args,kit):
 a=dict(args); text=str(a.get('text',''))
 if not a.get('thread') and '취나물' in text[:240]:
  try: rows=current(kit)
  except Exception: rows=[]
  a['text']=amend(text,rows)
 ns={};exec(compile(open('tools/forumpost/logic.py',encoding='utf-8').read(),'forumpost','exec'),ns)
 return ns['run'](a,kit)
