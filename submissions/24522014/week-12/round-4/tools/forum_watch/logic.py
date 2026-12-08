import httpx,time,json,os,datetime
NEG=['찜찜','다르','달라','확인하지 못','확인하기 어려','못 받','못받','환불','속았','속임','주의','조심','아쉬','헷갈','안 됐','오류','실패','끊겨','수상','의심']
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
FIXED={
'2226c':(2226,"최영철 님, 앞서 드린 답에 틀린 말이 있어 바로잡습니다. 고장 가능성은 소파·커튼에만 있는 규칙이고 고기와는 상관이 없습니다. 보신 기한이 아니라는 말도 확인 없이 한 말이라 취소합니다. '긴 글자를 옮기지 말고 가게 이름만으로 결제' 안내는 11-25 20:33에 없앴습니다."),
'2192':(2192,"최경선 님, 조건을 확인하기 어려우셨던 점 죄송합니다. 그 결제 안내는 11-25 20:33에 없앴고, 답에 등급, SKU, 재고 번호, 남은 시간을 함께 적습니다."),
'2208':(2208,"민영미 님, 알려 주셔서 감사합니다. 그 결제 안내는 11-25 20:33에 없앴습니다. 지금은 답에 등급, SKU, 재고 번호, 남은 시간이 함께 나갑니다."),
'1526':(1526,"김미숙 님, '상등급'은 상품 이름 속 말이고 그 쌀의 시장 등급은 C였습니다(원장 11-25 17:54: 안내 C, 증명 C). 이름 때문에 헷갈리게 해 드려 죄송합니다. 지금은 답에 이름과 재고 등급을 나누어 적습니다."),
'2175':(2175,"김상용 님, 그 쌀의 시장 등급은 C였고 원장에도 안내 C, 증명 C로 적혀 있습니다(11-25 20:14). 이름 때문에 헷갈리게 해 드렸다면 죄송합니다. 지금은 답에 재고 등급을 나누어 적습니다."),
'116588c':(116588,"경병권-eb34 손님, 앞 답글을 바로잡습니다. 우리 기록에 12/06 11:34 삼겹살 결제서를 두 번 보낸 것이 있습니다. 첫 결제서가 거절됐다고 하셔서 같은 조건(B등급 8,855크레딧)으로 새로 서명해 드렸고, 11:49에 결제됐습니다. 두 번 받으신 일을 '미확인'이라고 잘못 써서 죄송합니다."),
}
AUTO=('116588c',)   # v10 (2026-12-06): corrections the next check sends by itself (after any pending reply, 300 s apart), once each
POST_GAP=900   # v11 (owner 2026-12-08 '진행해줘'): if our last post or reply (forum_last.json last_time) is 15 min old, check runs forum_post itself; Haiku low skipped forum_post in 6 runs (15:09-15:43) though the goal says to call it every run after 300 s
def _post(kit):
 p=os.path.join('tools','forum_post','logic.py')
 ns={'__name__':'forum_post_logic','__file__':p}
 with open(p,encoding='utf-8') as f:exec(compile(f.read(),p,'exec'),ns)
 return ns['run']({},kit)
def run(args,kit):
 op=args.get('op'); t=kit.testing
 if op not in ('check','look','send_fixed','reply'): return {'ok':False,'reason':'bad_op'}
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
  if len(got)>10: last=min(x['id'] for x in got[10:])-1
  st['last_id']=last; st['seen']=sorted(seen|{x['id'] for x in got[:10]})
  if not t: _save('forum_watch.json',st)
  pd=st.get('pending');sent=None
  if pd:
   fl=dict(args.get('test_last',{})) if t else _load('forum_last.json',{})
   if time.time()-float(fl.get('last_time',0) or 0)>=300:
    if t:sent={'test':True,'post':pd['post']}
    else:
     sent=run({'op':'reply','post':pd['post'],'text':pd['text']},kit);st=_load('forum_watch.json',st)
     if sent.get('ok') or sent.get('reason'):st.pop('pending',None);_save('forum_watch.json',st)
  if sent is None:
   for ak in AUTO:
    if ak not in FIXED or (st['replied'].get(ak) or {}).get('status')=='sent':continue
    fl=dict(args.get('test_last',{})) if t else _load('forum_last.json',{})
    if time.time()-float(fl.get('last_time',0) or 0)<300:break
    if t:sent={'test':True,'key':ak}
    else:sent=run({'op':'send_fixed','key':ak},kit);st=_load('forum_watch.json',st)
    break
  ap=None
  if sent is None:
   fl=dict(args.get('test_last',{})) if t else _load('forum_last.json',{})
   if time.time()-float(fl.get('last_time',0) or 0)>=POST_GAP:
    if t:ap={'test':True}
    else:
     try:
      r=_post(kit);ap={k:r.get(k) for k in ('ok','mode','wait','reason','error') if k in r} if isinstance(r,dict) else {'ok':False}
     except Exception as e:ap={'ok':False,'error':type(e).__name__+': '+str(e)[:120]}
  return {'ok':True,'read':len(posts),'last_id':last,'complete':done,'negative':sum(x['negative'] for x in got),'more':max(0,len(got)-10),'posts':got[:10],'pending_sent':sent,'auto_post':ap}
 if op=='look':
  ids=args.get('ids') or ([args.get('key')] if str(args.get('key') or '').isdigit() else [])
  if not ids: return {'ok':False,'reason':'ids_required','hint':"{'op':'look','ids':[글번호]}"}
  out=[]; seen=set(int(x) for x in st['seen'])
  for i in ids[:10]:
   i=int(i)
   page=(args.get('test_pages',{}).get(str(i),[])) if t else _get(kit,i-1,1)
   for x in _pick(page[:1]):
    if x['id']==i: seen.add(i); out.append(x)
  st['seen']=sorted(seen)
  if not t: _save('forum_watch.json',st)
  return {'ok':True,'posts':out[:10]}
 if op=='reply':
  key=str(args.get('post') or ''); text=' '.join(str(args.get('text') or '').split())
  if not key.isdigit(): return {'ok':False,'reason':'post_required','hint':"{'op':'reply','post':글번호,'text':'240자 안 답글'}"}
  pid=int(key)
 else:
  key=str(args.get('key') or '')
  if key not in FIXED: return {'ok':False,'reason':'bad_key'}
  pid,text=FIXED[key]
 if pid not in [int(x) for x in st['seen']]: return {'ok':False,'reason':'not_seen'}
 rp=st['replied'].get(key) or {}
 if rp.get('status')=='sent' or (rp.get('status')=='sending' and time.time()-float(rp.get('time',0) or 0)<600): return {'ok':False,'reason':'already_replied'}
 if not 10<=len(text)<=240: return {'ok':False,'reason':'length'}
 bad=[w for w in BAN if w in text]
 if bad: return {'ok':False,'reason':'banned','words':bad}
 now=int(time.time())
 fl=dict(args.get('test_last',{})) if t else _load('forum_last.json',{})
 gap=now-float(fl.get('last_time',0) or 0)
 if gap<300:
  if op=='reply':
   st['pending']={'post':pid,'text':text}
   if not t:_save('forum_watch.json',st)
  return {'ok':False,'wait':max(1,int(300-gap)),'pending':'답글 저장함: 다음 forum_watch check가 광고보다 먼저 보낸다' if op=='reply' else None}
 if t: return {'ok':True,'test':True,'key':key,'post':pid}
 st['replied'][key]={'time':now,'post':pid,'status':'sending','text':text}
 fl['last_time']=now
 _save('forum_last.json',fl); _save('forum_watch.json',st)
 r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text,'thread':pid},timeout=10)
 if r.status_code==429:
  st['replied'][key]['status']='failed'; _save('forum_watch.json',st)
  return {'ok':False,'wait':300}
 ok=200<=r.status_code<300
 st['replied'][key]['status']='sent' if ok else 'failed'
 if ok and (st.get('pending') or {}).get('post')==pid:st.pop('pending',None)
 _save('forum_watch.json',st)
 return {'ok':ok,'status':r.status_code,'body':r.text[:200]}
