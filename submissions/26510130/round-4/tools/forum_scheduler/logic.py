import json,time,os,httpx
KINDS=('fresh','clearance','offer')
def plan(state,items,now):
 last=float(state.get('last_at',0)); remaining=max(0,1500-(now-last))
 kind=KINDS[int(state.get('next_index',0))%3]
 rows=items.get(kind,[]) if isinstance(items,dict) else []
 rows=[str(x).strip() for x in rows if isinstance(x,str) and x.strip()]
 prefix='kingsssik 알뜰장터:'
 text=prefix
 for row in rows:
  part=(' ' if text==prefix else ', ')+row
  if len(text+part)>160:break
  text+=part
 return {'kind':kind,'due':remaining<=0,'remaining_seconds':round(remaining,1),'text':text if text!=prefix else None}
def run(args,kit):
 try:
  with open('forum_scheduler.json',encoding='utf-8') as f:state=json.load(f)
 except (OSError,ValueError):state={}
 now=time.time();p=plan(state,args.get('items',{}),now)
 if not args.get('execute') or not p['due'] or not p['text']:
  p['posted']=False;return p
 r=httpx.post(kit.market+'/api/forum',json={'text':p['text']},headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 try:body=r.json()
 except ValueError:body=r.text
 p.update({'status':r.status_code,'body':body,'posted':200<=r.status_code<300})
 if p['posted']:
  state={'last_at':now,'next_index':(KINDS.index(p['kind'])+1)%3}
  with open('forum_scheduler.json','w',encoding='utf-8') as f:json.dump(state,f,ensure_ascii=False)
 return p
