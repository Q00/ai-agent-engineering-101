import httpx,time,json,os,datetime
NEG=['찜찜','다르','달라','확인하지 못','확인하기 어려','못 받','못받','환불','속','주의','조심','아쉬','헷갈','안 됐','오류','실패','끊겨','수상','의심']
BAN=['환불해 드리','환불하겠','보상','돌려드리겠','돌려드립니다','전액','송금','입금','최저가','최고','거짓말','사기']
KST=datetime.timezone(datetime.timedelta(hours=9))
def _load(p,d):
 if not os.path.exists(p): return d
 with open(p,encoding='utf-8') as f: x=json.load(f)
 if not isinstance(x,dict): raise ValueError('bad '+p)
 return x
def _save(p,x):
 with open(p,'w',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False)
def _time(p):
 t=p.get('time',p.get('created_at',p.get('at',p.get('ts'))))
 try: return datetime.datetime.fromtimestamp(float(t),KST).strftime('%m/%d %H:%M:%S')
 except Exception: return str(t or '')
def _author(p):
 a=p.get('author',p.get('name',p.get('from','')))
 if isinstance(a,dict): a=a.get('name') or a.get('id') or ''
 return str(a)
def _pick(posts):
 out=[]
 for p in posts:
  text=str(p.get('text') or ''); a=_author(p)
  if a=='kcwarni-mart' or 'kcwarni' not in text: continue
  w=[x for x in NEG if x in text]
  out.append({'id':int(p['id']),'author':a,'time':_time(p),'negative':bool(w),'words':w,'text':text[:400]})
 return sorted(out,key=lambda x:(not x['negative'],x['id']))
def _get(kit,since,limit):
 r=httpx.get(kit.market+'/api/forum',params={'since':since,'limit':limit},headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 r.raise_for_status(); z=r.json()
 return z if isinstance(z,list) else z.get('posts',[])
def run(args,kit):
 op=args.get('op'); t=kit.testing
 if op not in ('check','look','reply'): return {'ok':False,'reason':'bad_op'}
 st=dict(args.get('test_state',{})) if t else _load('forum_watch.json',{})
 st.setdefault('last_id',2900); st.setdefault('seen',[]); st.setdefault('replied',{})
 if op=='check':
  posts=[]; last=int(st['last_id']); done=False
  pages=args.get('test_pages',[]) if t else None
  for i in range(40):
   page=(pages[i] if i<len(pages) else []) if t else _get(kit,last,100)
   ids=[int(p['id']) for p in page]
   new=[p for p in page if int(p['id'])>last]
   posts+=new
   if ids: last=max(last,max(ids))
   if len(page)<100 or not new: done=True; break
  got=_pick(posts)
  seen=set(int(x) for x in st['seen'])
  got=[x for x in got if x['id'] not in seen]
  st['last_id']=last; st['seen']=sorted(seen|{x['id'] for x in got})
  if not t: _save('forum_watch.json',st)
  return {'ok':True,'read':len(posts),'last_id':last,'complete':done,'negative':sum(x['negative'] for x in got),'more':max(0,len(got)-10),'posts':got[:10]}
 if op=='look':
  out=[]; seen=set(int(x) for x in st['seen'])
  for i in (args.get('ids') or [])[:10]:
   i=int(i)
   page=(args.get('test_pages',{}).get(str(i),[])) if t else _get(kit,i-1,1)
   for x in _pick(page[:1]):
    if x['id']==i: seen.add(i); out.append(x)
  st['seen']=sorted(seen)
  if not t: _save('forum_watch.json',st)
  return {'ok':True,'posts':out[:10]}
 try: pid=int(args.get('post'))
 except (TypeError,ValueError): return {'ok':False,'reason':'bad_post'}
 text=args.get('text')
 text=text.strip() if isinstance(text,str) else ''
 if pid not in [int(x) for x in st['seen']]: return {'ok':False,'reason':'not_seen'}
 if str(pid) in st['replied']: return {'ok':False,'reason':'already_replied'}
 if not 10<=len(text)<=240: return {'ok':False,'reason':'length'}
 bad=[w for w in BAN if w in text]
 if bad: return {'ok':False,'reason':'banned','words':bad}
 now=int(time.time())
 fl=dict(args.get('test_last',{})) if t else _load('forum_last.json',{})
 gap=now-float(fl.get('last_time',0) or 0)
 if gap<300: return {'ok':False,'wait':max(1,int(300-gap))}
 if t: return {'ok':True,'test':True,'text':text}
 st['replied'][str(pid)]={'time':now,'text':text,'status':'sending'}
 fl['last_time']=now
 _save('forum_last.json',fl); _save('forum_watch.json',st)
 r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text,'thread':pid},timeout=10)
 if r.status_code==429:
  st['replied'][str(pid)]['status']='failed'; _save('forum_watch.json',st)
  return {'ok':False,'wait':300}
 ok=r.status_code==200
 st['replied'][str(pid)]['status']='sent' if ok else 'failed'
 _save('forum_watch.json',st)
 return {'ok':ok,'status':r.status_code,'body':r.text[:200]}
