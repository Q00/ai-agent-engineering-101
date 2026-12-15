import os,json,time,tempfile,fcntl
MAXH=8
def _path(args):
 p=args.get('_path') or os.environ.get('TASK_POLICY_PATH') or 'data/task_policy.json'
 if '..' in p:raise ValueError('bad path')
 return p
def _load(P):
 if os.path.exists(P):
  with open(P,encoding='utf8') as f:return json.load(f)
 return {'policies':[],'tasks':[]}
def _save(s,P):
 d=os.path.dirname(P)
 if d:os.makedirs(d,exist_ok=True)
 fd,tmp=tempfile.mkstemp(prefix='.tasks-',dir=d or '.')
 try:
  with os.fdopen(fd,'w',encoding='utf8') as f:
   json.dump(s,f,ensure_ascii=False,indent=1);f.flush();os.fsync(f.fileno())
  os.replace(tmp,P)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def _find(s,i):
 t=next((x for x in s['tasks'] if x['id']==i),None)
 if not t:raise ValueError('task not found: '+str(i))
 return t
def _trim(t):
 h=t.get('history') or []
 if len(h)>MAXH:t['history']=h[-MAXH:]
 return t
def _line(t,now):
 la=(t.get('history') or [{}])[-1].get('at') if t.get('history') else None
 return {'id':t['id'],'p':t.get('priority',3),'title':(t.get('title') or '')[:48],'age_m':int((now-t.get('created',now))//60),'last_m':int((now-la)//60) if la else None,'next':(t.get('next_action') or '')[:60],'n':len(t.get('history') or [])}
def _open(s):
 op=[x for x in s['tasks'] if x.get('status')=='open']
 op.sort(key=lambda x:(x.get('priority',3),x.get('created',0)))
 return op
def _pick(s,op,want=None):
 if want:
  t=next((x for x in op if x['id']==want),None)
  if t:return t
 cur=s.get('active')
 if cur:
  t=next((x for x in op if x['id']==cur),None)
  if t:return t
 return op[0] if op else None
def run(args,kit):
 P=_path(args)
 with open((os.path.dirname(P) or '.')+'/task_policy.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  s=_load(P);now=int(time.time())
  s.setdefault('policies',[]);s.setdefault('tasks',[])
  mode=args.get('mode','review')
  def text(k,req=True,n=4000):
   v=str(args.get(k,'') or '').strip()
   if req and not v:raise ValueError(k+' required')
   return v[:n]
  if mode=='review':
   op=_open(s)
   act=s.get('active')
   if act and not any(x['id']==act for x in op):act=None
   if not act:act=op[0]['id'] if op else None
   return {'active':act,'open_count':len(op),'open':[_line(x,now) for x in op],'completed_count':sum(1 for x in s['tasks'] if x.get('status')=='completed'),'policies':[p['text'][:70] for p in s['policies']]}
  if mode=='active':
   if args.get('id'):
    t=_find(s,text('id',n=120))
    if t.get('status')!='open':raise ValueError('active task must be open')
    s['active']=t['id']
   op=_open(s)
   cur=s.get('active')
   if cur and not any(x['id']==cur for x in op):cur=None
   out={'active':cur,'open_count':len(op)}
   _save(s,P);return out
  if mode=='next':
   op=_open(s)
   if not op:return {'active':None,'note':'no open task'}
   t=_pick(s,op,args.get('id'))
   if not t:return {'active':None,'note':'no open task'}
   s['active']=t['id'];_save(s,P)
   return {'active':t['id'],'title':t.get('title'),'criteria':t.get('criteria'),'next_action':t.get('next_action'),'last':(t.get('history') or [{}])[-1] if t.get('history') else None}
  if mode=='policy':
   v=text('text')
   if not any(x['text']==v for x in s['policies']):s['policies'].append({'text':v,'created':now})
  elif mode=='add':
   i=text('id',n=120)
   if any(x['id']==i for x in s['tasks']):raise ValueError('duplicate id')
   p=int(args.get('priority',3))
   if not 1<=p<=5:raise ValueError('invalid priority')
   s['tasks'].append({'id':i,'title':text('title'),'criteria':text('criteria'),'next_action':text('next_action',False,600),'priority':p,'status':'open','created':now,'history':[]})
  elif mode=='update':
   t=_find(s,text('id',n=120))
   for k in ('title','criteria','next_action'):
    if args.get(k) is not None:t[k]=str(args.get(k))[:4000 if k!='next_action' else 600]
   if args.get('priority') is not None:
    p=int(args['priority'])
    if not 1<=p<=5:raise ValueError('invalid priority')
    t['priority']=p
   if args.get('status'):
    st=str(args['status'])
    if st not in ('open','completed','archived','paused'):raise ValueError('invalid status')
    t['status']=st
    if st=='completed':t['completed']=now
   _trim(t)
  elif mode=='progress':
   t=_find(s,text('id',n=120))
   if t.get('status')!='open':raise ValueError('open task not found')
   d=text('detail')
   t.setdefault('history',[]).append({'at':now,'kind':'progress','detail':d})
   if args.get('next_action') is not None:t['next_action']=str(args['next_action'])[:600]
   s['active']=t['id']
   _trim(t)
  elif mode=='complete':
   t=_find(s,text('id',n=120))
   d=text('detail')
   if len(d)<12:raise ValueError('completion evidence required')
   t.setdefault('history',[]).append({'at':now,'kind':'complete','detail':d})
   t['status']='completed';t['completed']=now;_trim(t)
   if s.get('active')==t['id']:s['active']=None
  elif mode=='consolidate':
   into=text('into',n=120)
   ids=[str(x) for x in (args.get('ids') or [])]
   if not ids:raise ValueError('ids required')
   tgt=next((x for x in s['tasks'] if x['id']==into),None)
   if not tgt:
    tgt={'id':into,'title':text('title',False,400) or into,'criteria':text('criteria',False,2000),'next_action':text('next_action',False,600),'priority':int(args.get('priority',3)),'status':'open','created':now,'history':[]}
    s['tasks'].append(tgt)
   merged=0
   for i in ids:
    if i==into:continue
    t=next((x for x in s['tasks'] if x['id']==i),None)
    if not t:continue
    if t.get('status')=='open':
     for h in (t.get('history') or [])[-3:]:
      tgt.setdefault('history',[]).append({'at':h.get('at',now),'kind':'merged','detail':'['+i+'] '+str(h.get('detail',''))[:300]})
     tgt['priority']=min(tgt.get('priority',3),t.get('priority',3))
     t['status']='archived';t['merged_into']=into;merged+=1
   if args.get('criteria'):tgt['criteria']=str(args['criteria'])[:4000]
   if args.get('next_action') is not None:tgt['next_action']=str(args['next_action'])[:600]
   _trim(tgt)
   s['active']=into
   out={'ok':True,'into':into,'merged':merged}
   _save(s,P);return out
  elif mode=='archive':
   ids=[str(x) for x in (args.get('ids') or [])]
   if not ids:raise ValueError('ids required')
   n=0
   for t in s['tasks']:
    if t.get('status')=='open' and t['id'] in ids:
     t['status']='archived';n+=1
     if s.get('active')==t['id']:s['active']=None
   out={'ok':True,'archived':n};_save(s,P);return out
  else:raise ValueError('invalid mode')
  _save(s,P)
  return {'ok':True,'mode':mode,'active':s.get('active')}
