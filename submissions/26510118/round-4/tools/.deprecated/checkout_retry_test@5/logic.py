from pathlib import Path
from copy import deepcopy
from hashlib import sha256
import fcntl,re

def candidate(g):
 s=g['patched']()
 def edit(a,b):
  nonlocal s
  assert s.count(a)==1,a
  s=s.replace(a,b,1)
 edit(' detail=bool'," again=again or bool(h('invoice_err')) or bool(re.search(r'서명.{0,20}(?:확인\\s*안|검증.{0,5}실패|오류|유효하지)',s))\n detail=bool")
 edit(" buy=bool((order or need or yes and (yes[0].strip('.! ') not in r['affirmations'] or m.get('offer'))) and not h('negative'))", " buy_words=any(z[0].strip('.! ,') not in r['affirmations'] for v in re.findall(r'[^.?!\\n]+[.?!]?',s) if not v.endswith('?') for z in re.finditer(r['patterns']['buy'],v))\n if m.get('offer') and re.sub(r'[.! ,]+$','',s) in r['affirmations'] and not (order or need or again or h('negative')):return out(F+'구매를 원하시면 구매 의사를 말씀해 주세요.')\n buy=bool((order or need or buy_words) and not h('negative'))")
 edit(' given_budget=b;q=code or (o if'," given_budget=b;prior_item=q or m.get('item');q=code or (o if")
 edit('m.update(item=q,budget=b,step=z,terms=terms)',"m.update(item=(prior_item or q) if o else q,budget=b,step=z,terms=terms)")
 edit("   if l.get('key')==key and u","   if l.get('key')==key and l['expires_at']>t and u")
 edit('  n=price(u,p,t,z,b)',"  n=price(u,p,t,z,b)\n  if quote and len(quote)==3 and z==m.get('quote_step') and quote[2]==u['grade']:\n   v=economic_base(u,p,t);qn=quote[1]\n   if v and type(qn) is int and v[0]<=qn<=u['list_price'] and (not b or qn<=b):n=qn")
 edit("m['quote']=[u['unit'],n] if len(A)==1 else None","m['quote']=[u['unit'],n,u['grade']] if len(A)==1 else None;m['quote_step']=z\n if buy and quote and len(A)==1 and (len(quote)!=3 or quote[2]!=u['grade'] or quote[1]!=n):buy=False")
 exec(compile(s.replace("D/'checkout_locks.lock'","D/'ctrt_checkout_locks.lock'"),'<sandbox-candidate>','exec'),g)
 base=g['bounds'];g['economic_base']=base
 def bounds(u,p,t):
  v=base(u,p,t)
  if not v:return v
  lo,hi=v;z=p['adjustable'].get('competition_first_prices',{}).get(u['sku'],{})
  if isinstance(z,dict) and z.get('grade')==u['grade'] and type(z.get('price')) is int and z['price']>0 and type(z.get('until')) is int and t<z['until']:hi=max(lo,min(hi,z['price']))
  return lo,hi
 g['bounds']=bounds
 return base

def run(a,k):
 if a not in ({},{'op':'competition'}):raise ValueError('invalid op')
 src=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(src,'<local-response>','exec'),g)
 p=deepcopy(g['load']('policy'));r=g['load']('talk_rules');t=1795831609;s='G84e88e11';uid='fixture-dryer';u=dict(sku=s,unit=uid,name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443821,supplied_at=t-10,grade='A');units=[u];mem={};locks={};signs=[];valid=[True];now=[t]
 base=candidate(g) if a else g['bounds'];loader,saver,adder=g['load'],g['save'],g['add']
 def read(c,path,**kw):
  if path=='inventory':return dict(units=units,restock={'open':True})
  if path=='catalog':return dict(items=units)
  if path=='shops':return dict(shops=[])
  raise AssertionError(path)
 class K:
  def token(self,*a):return 'fixture'
  def sign_jwt(self,p,*a):signs.append(p['task']);return 'mock-'+p['task']
 g.update(read=read,add=lambda *a,**kw:None,save=lambda *a:None,verify=lambda c,k,j,p:valid[0] and j=='mock-'+p['task'])
 def call(text,key='same',x=('problem','건조기',None,False)):
  return g['decide'](None,K(),r,p,mem.setdefault(key,{}),locks,now[0],x,set(),'fixture',key,text)
 buy='건조기 결제서 보내 주세요.';retry='결제서 다시 보내 주세요.';err='서명이 확인 안 됩니다.';plain=('problem',None,None,False)
 if not a:
  j=call(buy).get('data');assert j and len(signs)==1
  v=call(retry).get('data')==j;named=call('건조기 '+err).get('data')==j;unnamed=call(err,x=plain).get('data')==j;other=call(err,'other',plain);paid=call('입금했는데 '+err,x=plain);units.clear();missing=call(err,x=plain)
  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),explicit_retry=v,signature_error_same=named,signature_error_no_item=unnamed,other_without_jwt='data' not in other,paid_deferred=paid.get('defer') is True,missing_without_jwt='data' not in missing,sign_count=len(signs))
 tbl=p['adjustable']['competition_first_prices']={};price=g['price'];lo,hi=base(u,p,t)
 def put(n,grade='A',until=t+600):tbl[s]=dict(price=n,grade=grade,until=until)
 assert price(u,p,t,0,None)==hi
 put(659840);assert price(u,p,t,0,None)==659840 and price(u,p,t,0,lo-1) is None and price(u,p,t,0,lo)==lo and price(u,p,t,2,None)==lo and price(dict(u,grade='B'),p,t,0,None)==hi
 for n,want in [(1,lo),(True,hi),(900000,hi)]:
  put(n);assert price(u,p,t,0,None)==want
 put(659840,until=t);assert price(u,p,t,0,None)==hi
 put(659840)
 for unit in [dict(u,supplied_at=t-25*3600),dict(u,cost=650000)]:
  m,h=base(unit,p,t);assert price(unit,p,t,0,None)==max(m,min(h,659840))
 ask=('ask','건조기',None,False);ack=('buy',None,None,True)
 shown=call('건조기 있나요?',x=ask);assert '659,840' in shown['reply'] and not locks
 pub={};exec(compile(Path('tools/shop_publicity/logic.py').read_bytes(),'<local-publicity>','exec'),pub)
 pub['first_price']=lambda u,p,t:price(u,p,t,0,None)
 msg=pub['make']({'units':units},s,p,r['categories'],{},[],t);assert msg['ok'] and msg['unit']==uid and '659,840원' in msg['text']
 for text in ['네','네.','구매할게요?','구매 안 할게요.']:assert 'data' not in call(text,x=ack),text
 assert 'data' not in call('네, 구매할게요.','new',ack)
 mem['same']['quote']=mem['same']['quote'][:2];mem['same'].pop('quote_step',None)
 put(690000);renewal=call('네, 구매할게요.',x=ack);assert '690,000' in renewal['reply'] and 'data' not in renewal and not locks and not signs
 assert mem['same']['item']=='건조기' and mem['same']['quote']==[uid,690000,'A']
 put(659840);j=call(buy).get('data');assert j and locks[uid]['p']['price']==690000 and len(signs)==1
 put(1)
 for text,x in [(retry,plain),('건조기 '+err,('problem','건조기',None,False)),(err,plain)]:assert call(text,x=x).get('data')==j,text
 assert 'data' not in call(err,'other',plain) and 'data' not in call(buy,'other')
 assert call('입금했는데 '+err,x=plain).get('defer') is True
 valid[0]=False;assert 'data' not in call(err,x=plain);valid[0]=True
 u['grade']='B';assert 'data' not in call(err,x=plain);u['grade']='A'
 now[0]=locks[uid]['expires_at'];assert 'data' not in call(err,x=plain);now[0]=t
 units.clear();assert 'data' not in call(err,x=plain) and len(signs)==1;units.append(u)
 for key in ('grade','budget'):
  locks.clear();put(659840);call('건조기 있나요?',key,ask)
  if key=='grade':u['grade']='B'
  result=call('건조기 구매할게요.',key,('buy','건조기',lo if key=='budget' else None,True));assert 'data' not in result and not locks,result
  u['grade']='A'
 with Path('data/ctrt_guard.lock').open('a') as guard:
  fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
  for n in ('checkouts','journal','inquiries'):
   with Path('data/ctrt_'+n+'.jsonl').open('w'):pass
  g.update(load=lambda n,*d:loader('ctrt_'+n,*d),save=lambda n,x:saver('ctrt_'+n,x),add=lambda n,**x:adder('ctrt_'+n,**x))
  for n,v in [('policy',p),('talk_rules',r),('checkout_locks',{}),('talk_memory',{})]:g['save'](n,v)
  async def model(*a):return ('ask','건조기',None,False)
  class Clock:
   def time(self):return now[0]
   strftime=staticmethod(g['time'].strftime)
   gmtime=staticmethod(g['time'].gmtime)
  g.update(model=model,time=Clock(),shop_intake=lambda a:None)
  def req(ctx,text=buy):return dict(text=text,context_id=ctx,claimed_from='fixture')
  seen=[]
  def competing(c,path,**kw):
   if path=='inventory' and not seen:
    # A marker makes a missed flock fail cleanly instead of recursing.
    seen.append(None);seen[0]=g['_run_v10'](req('other'),K())
   return read(c,path,**kw)
  g['read']=competing;cnt=len(signs)
  a1=g['_run_v10'](req('first'),K());g['read']=read
  assert a1.get('data') and len(seen)==1 and 'data' not in seen[0] and len(signs)==cnt+1,(a1,seen)
  saved=g['load']('checkout_locks');assert set(saved)=={uid} and saved[uid]['j']==a1['data']['checkout_jwt']
  assert 'data' not in g['_run_v10'](req('other'),K())
  assert g['_run_v10'](req('first',err),K()).get('data')==a1['data'] and len(signs)==cnt+1
  now[0]=saved[uid]['expires_at'];q=g['_run_v10']({'op':'prune_locks'},K());assert q.get('expired_removed')==1 and g['load']('checkout_locks')=={} and 'data' not in g['_run_v10'](req('first',err),K()) and len(signs)==cnt+1
  for n in ('talk_memory','policy','talk_rules'):g['save'](n,{})
  for n in ('checkouts','journal','inquiries'):
   with Path('data/ctrt_'+n+'.jsonl').open('w'):pass
 return dict(ok=True,candidate_only=True,cases=['first_price','supply_targets_separate','price_bounds','budget','ladder','wrong_grade','expired_evidence','bare_affirmation','explicit_consent_legacy','unchanged_quote','grade_change_reconsent','budget_change_reconsent','jwt_explicit_retry','jwt_signature_error_named','jwt_signature_error_unnamed','other_context_denied','reported_payment_deferred','verify_failure_denied','expired_denied','missing_stock_denied','forum_make_price','real_flock_contention','atomic_file_save_and_prune'],limitations=['mocked_signature','reported_payment_only_not_chain_scan','forum_price_dependency_injected'],logic_sha256=sha256(src).hexdigest())
