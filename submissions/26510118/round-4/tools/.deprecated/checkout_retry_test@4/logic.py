from pathlib import Path
from hashlib import sha256
from copy import deepcopy

def competition_bounds(base,u,p,t):
 v=base(u,p,t)
 if not v:return v
 lo,hi=v; row=p['adjustable'].get('competition_first_prices',{}).get(u['sku'],{})
 if isinstance(row,dict) and row.get('grade')==u['grade'] and type(row.get('price')) is int and row['price']>0 and type(row.get('until')) is int and t<row['until']:
  hi=max(lo,min(hi,row['price']))
 return lo,hi

def candidate(g):
 s=g['patched']()
 def edit(a,b):
  nonlocal s
  assert s.count(a)==1,a
  s=s.replace(a,b,1)
 a=" buy=bool((order or need or yes and (yes[0].strip('.! ') not in r['affirmations'] or m.get('offer'))) and not h('negative'))"
 edit(a," buy_words=any((z[0].strip('.! ,') not in r['affirmations']) for v in re.findall(r'[^.?!\\n]+[.?!]?',s) if not v.endswith('?') for z in re.finditer(r['patterns']['buy'],v))\n if m.get('offer') and re.sub(r'[.! ,]+$','',s) in r['affirmations'] and not (order or need or again or h('negative')):return out(F+'구매를 원하시면 구매 의사를 말씀해 주세요.')\n buy=bool((order or need or buy_words) and not h('negative'))")
 edit(' given_budget=b;q=code or (o if',' given_budget=b;prior_item=q or m.get(\'item\');q=code or (o if')
 edit('m.update(item=q,budget=b,step=z,terms=terms)',"m.update(item=(prior_item or q) if o else q,budget=b,step=z,terms=terms)")
 edit('  n=price(u,p,t,z,b)',"  n=price(u,p,t,z,b)\n  if quote and len(quote)==3 and z==m.get('quote_step') and quote[2]==u['grade']:\n   v=economic_base(u,p,t);qn=quote[1]\n   if v and type(qn) is int and v[0]<=qn<=u['list_price'] and (not b or qn<=b):n=qn")
 edit("m['quote']=[u['unit'],n] if len(A)==1 else None","m['quote']=[u['unit'],n,u['grade']] if len(A)==1 else None;m['quote_step']=z\n if buy and quote and len(A)==1 and (len(quote)!=3 or quote[2]!=u['grade'] or quote[1]!=n):buy=False")
 exec(compile(s,'<candidate-only>','exec'),g)
 base=g['bounds'];g['economic_base']=base;g['bounds']=lambda u,p,t:competition_bounds(base,u,p,t)
 return base

def run(a,k):
 if a not in ({},{'op':'competition'}):raise ValueError('invalid op')
 b=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(b,'<local-response-regression>','exec'),g)
 r=g['load']('talk_rules');p=deepcopy(g['load']('policy'));t=1795831609
 sku='G84e88e11';u=dict(sku=sku,unit='test-dryer',name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443821,supplied_at=t-10,grade='A');units=[u];mem={};L={};signs=[]
 base=candidate(g) if a else g['bounds']
 g.update(read=lambda c,x,**kw:{'units':units,'restock':{'open':True}} if x=='inventory' else {'items':units},add=lambda *a,**kw:None,save=lambda *a:None,verify=lambda c,k,j,p:j==p['task'])
 class K:
  def token(self,*a):return 'fixture'
  def sign_jwt(self,p,*a):signs.append(p['task']);return p['task']
 def call(s,key='same',x=('problem','건조기',None,False),codes=()):
  return g['decide'](None,K(),r,p,mem.setdefault(key,{}),L,t,x,set(codes),'fixture',key,s)
 if a:
  tbl=p['adjustable']['competition_first_prices']={};price=g['price'];lo,hi=base(u,p,t)
  def put(n,grade='A',until=t+600):tbl[sku]=dict(price=n,grade=grade,until=until)
  assert price(u,p,t,0,None)==hi
  put(659840);assert price(u,p,t,0,None)==659840 and price(u,p,t,0,lo-1) is None
  assert price(u,p,t,0,lo)==lo and price(u,p,t,2,None)==lo and price(dict(u,grade='B'),p,t,0,None)==hi
  for cp,want in [(1,lo),(True,hi),(900000,hi)]:
   put(cp);assert price(u,p,t,0,None)==want
  put(659840,until=t);assert price(u,p,t,0,None)==hi
  put(659840)
  exp=dict(u,supplied_at=t-25*3600);l2,h2=base(exp,p,t);assert competition_bounds(base,exp,p,t)==(l2,max(l2,min(h2,659840)))
  costlier=dict(u,cost=650000);l3,h3=base(costlier,p,t);assert l3>659840 and price(costlier,p,t,0,None)==l3
  ask=('ask','건조기',None,False); ack=('buy',None,None,True)
  shown=call('건조기 있나요?',x=ask);assert '659,840' in shown['reply'] and not L
  for s in ['네','네.','구매할게요?','구매 안 할게요.']:
   assert 'data' not in call(s,x=ack),s
  assert 'data' not in call('네, 구매할게요.','new',ack)
  # Convert a real shown quote to the legacy shape. The next price must be produced by decide.
  mem['same']['quote']=mem['same']['quote'][:2];mem['same'].pop('quote_step',None)
  put(690000); renewal=call('네, 구매할게요.',x=ack)
  assert '690,000' in renewal['reply'] and 'data' not in renewal and not L and not signs,renewal
  assert mem['same']['item']=='건조기' and mem['same']['quote']==[u['unit'],690000,'A']
  put(659840)
  n=call('건조기 결제서 보내 주세요.');assert n.get('data') and L[u['unit']]['p']['price']==690000 and len(signs)==1,n
  put(1)
  assert call('결제서 다시 보내 주세요.',x=('problem',None,None,False)).get('data')==n['data'] and len(signs)==1
  assert 'data' not in call('건조기 결제서 보내 주세요.','other')
  units.clear();assert 'data' not in call('건조기 결제서 보내 주세요.')
  return dict(ok=True,candidate_only=True,cases=['first_price','distinct_from_supply_targets','budget','ladder','economic_floor','wrong_grade','expired_evidence','bare_affirmation_with_offer','explicit_consent_reoffers_legacy','unissued_quote_preserved','same_jwt_after_price_change','unit_lock_sequential','missing_stock'],logic_sha256=sha256(b).hexdigest())
 j=call('건조기 결제서 보내 주세요.').get('data');assert j and len(L)==len(signs)==1
 old=call('결제서 다시 보내 주세요.').get('data')==j
 q='건조기 서명이 확인 안 됩니다.';v=call(q);plain=call('서명이 확인 안 됩니다.',x=('problem',None,None,False));other=call(q,'other');paid=call('건조기 값을 이미 입금했는데 서명이 확인 안 됩니다.');units.clear();missing=call(q)
 return dict(ok=True,logic_sha256=sha256(b).hexdigest(),explicit_retry=old,signature_error_same=v.get('data')==j,signature_error_no_item=plain.get('data')==j,other_without_jwt='data' not in other,paid_deferred=paid.get('defer') is True,missing_without_jwt='data' not in missing,one_signature=len(signs)==1)