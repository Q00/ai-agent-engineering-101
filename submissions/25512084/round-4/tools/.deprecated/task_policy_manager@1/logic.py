import os,json,time,tempfile,fcntl
P='data/task_policy.json'
def run(args,kit):
 os.makedirs('data',exist_ok=True)
 with open('data/task_policy.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  if os.path.exists(P):
   with open(P,encoding='utf8') as f:s=json.load(f)
  else:s={'policies':[],'tasks':[]}
  mode=args.get('mode','review');now=int(time.time())
  def text(k):
   v=str(args.get(k,'')).strip()
   if not v:raise ValueError(k+' required')
   return v[:4000]
  if mode=='review':return {'policies':s['policies'],'open_tasks':sorted([x for x in s['tasks'] if x['status']=='open'],key=lambda x:(x['priority'],x['created'])),'completed':[x for x in s['tasks'] if x['status']=='completed'][-20:]}
  if mode=='policy':
   v=text('text')
   if not any(x['text']==v for x in s['policies']):s['policies'].append({'text':v,'created':now})
  elif mode=='add':
   i=text('id')
   if any(x['id']==i for x in s['tasks']):raise ValueError('duplicate id')
   p=int(args.get('priority',3))
   if not 1<=p<=5:raise ValueError('invalid priority')
   s['tasks'].append({'id':i,'title':text('title'),'criteria':text('criteria'),'priority':p,'status':'open','created':now,'history':[]})
  elif mode in ('progress','complete'):
   i=text('id');t=next((x for x in s['tasks'] if x['id']==i),None)
   if not t or t['status']!='open':raise ValueError('open task not found')
   t['history'].append({'at':now,'kind':mode,'detail':text('detail')})
   if mode=='complete':t['status']='completed';t['completed']=now
  else:raise ValueError('invalid mode')
  fd,tmp=tempfile.mkstemp(prefix='.tasks-',dir='data')
  try:
   with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(s,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
   os.replace(tmp,P)
  finally:
   if os.path.exists(tmp):os.unlink(tmp)
  return {'ok':True,'mode':mode}
