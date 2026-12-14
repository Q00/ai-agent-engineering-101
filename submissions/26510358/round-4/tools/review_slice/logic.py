import json,re,base64
from pathlib import Path

def load(p):
 return json.loads(Path(p).read_text(encoding='utf8'))

def incident(unit):
 if not re.fullmatch(r'u-[a-f0-9]+',unit):raise ValueError('unit')
 h=load('holds.json');p=Path('customers.jsonl');out=[];key=unit.encode()
 with p.open('rb') as f:
  pos=max(0,p.stat().st_size-750000)
  if pos:f.seek(pos-1);prev=f.read(1);f.readline() if prev!=b'\n' else None
  for raw in f:
   if key not in raw:continue
   try:r=json.loads(raw)
   except (ValueError,UnicodeError):continue
   d=r.get('response_data') or {};rows=d.get('checkouts') or [d]
   for x in rows:
    t=x.get('checkout_jwt') or x.get('jwt') or ''
    try:
     y=t.split('.')[1];j=json.loads(base64.urlsafe_b64decode(y+'='*(-len(y)%4)))
    except (IndexError,ValueError,TypeError):j={}
    if j.get('unit')==unit or x.get('unit')==unit:out.append({'logged_at':r.get('at'),'iat':j.get('iat'),'shop_url':j.get('shop_url')})
 return {'cursor':h.get('_cursor'),'sold_indexed':unit in h.get('_sold',[]),'logged':out[-8:]}

def run(a,k):
 try:
  m=a.get('mode')
  if m=='incident':return {'ok':True,**incident(a.get('unit',''))}
  if m=='benchmark':
   b=load('benchmark.json');return {'ok':True,'at':b.get('at'),'gaps':repr(b.get('gaps',[]))[:600]}
  if m=='handler':
   options=[Path('tools/a2a_handler/logic.py'),Path('.tools/a2a_handler/logic.py'),Path('a2a_handler/logic.py')];p=next((p for p in options if p.is_file()),None)
   if p is None:return {'ok':False,'error':'handler source path unavailable; use read_tool'}
   text=p.read_text(encoding='utf8');s=max(0,int(a.get('start',0)));e=min(len(text),s+max(1,min(1000,int(a.get('limit',1000)))));return {'ok':True,'start':s,'next':e,'length':len(text),'text':text[s:e]}
  return {'ok':False,'error':'mode'}
 except (OSError,ValueError,TypeError,AttributeError) as e:return {'ok':False,'error':str(e)[:180]}
