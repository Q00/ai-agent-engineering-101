from pathlib import Path
from hashlib import sha256
from copy import deepcopy

def competition_bounds(base,u,p,t):
 v=base(u,p,t)
 if not v:return v
 lo,hi=v
 row=p['adjustable'].get('competition_first_prices',{}).get(u['sku'],{})
 if isinstance(row,dict) and row.get('grade')==u['grade'] and type(row.get('price')) is int and row['price']>0 and type(row.get('until')) is int and t<row['until']:
  hi=max(lo,min(hi,row['price']))
 return lo,hi

def run(a,k):
 if a not in ({},{'op':'competition'}):raise ValueError('invalid op')
 b=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(b,'<local-response-regression>','exec'),g)
 r=g['load']('talk_rules');p=deepcopy(g['load']('policy'));t=1795831609
 sku='G84e88e11';u=dict(sku=sku,unit='test-dryer',name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443821,supplied_at=t-10,grade='A');units=[u];m={};L={};signs=[]
 if a:
  src=g['patched']();old='  n=price(u,p,t,z,b)';new=old+"\n  if quote and z==m.get('quote_step',0) and (len(quote)==2 or quote[2]==u['grade']):\n   v=economic_base(u,p,t);qn=quote[1];n=qn if v and type(qn) is int and v[0]<=qn<=u['list_price'] and (not b or qn<=b) else None"
  assert src.count(old)==1;src=src.replace(old,new,1);old="m['quote']=[u['unit'],n] if len(A)==1 else None";assert src.count(old)==1;src=src.replace(old,"m['quote']=[u['unit'],n,u['grade']] if len(A)==1 else None;m['quote_step']=z",1);exec(compile(src,'<candidate-only>','exec'),g)
  base=g['bounds'];g['economic_base']=base;g['bounds']=lambda u,p,t:competition_bounds(base,u,p,t)
 g.update(read=lambda c,x,**kw:{'units':units,'restock':{'open':True}} if x=='inventory' else {'items':units},add=lambda *a,**kw:None,save=lambda *a:None,verify=lambda c,k,j,p:j==p['task'])
 class K:
  def token(self,*a):return 'fixture'
  def sign_jwt(self,p,*a):signs.append(p['task']);return p['task']
 def call(s,key='same',x=('problem','건조기',None,False)):
  return g['decide'](None,K(),r,p,m if key=='same' else {},L,t,x,set(),'fixture',key,s)
 if a:
  ra=p['adjustable'];tbl=ra['competition_first_prices']={};price=g['price'];lo,hi=base(u,p,t)
  def put(n,grade='A',until=t+600):tbl[sku]=dict(price=n,grade=grade,until=until)
  assert price(u,p,t,0,None)==hi
  put(659840);assert price(u,p,t,0,None)==659840 and price(u,p,t,0,lo-1) is None
  assert price(u,p,t,0,lo)==lo and price(u,p,t,2,None)==lo
  assert price(dict(u,grade='B'),p,t,0,None)==hi
  for cp,want in [(1,lo),(True,hi),(900000,hi)]:
   put(cp);assert price(u,p,t,0,None)==want
  put(659840,until=t);assert price(u,p,t,0,None)==hi
  put(659840)
  exp=dict(u,supplied_at=t-25*3600);l2,h2=base(exp,p,t);assert competition_bounds(base,exp,p,t)==(l2,max(l2,min(h2,659840)))
  costlier=dict(u,cost=650000);l3,h3=base(costlier,p,t);assert l3>659840 and price(costlier,p,t,0,None)==l3
  shown=call('건조기 있나요?',x=('ask','건조기',None,False));assert '659,840' in shown['reply'] and not L
  put(690000);assert '690,000' in call('건조기 있나요?','other',('ask','건조기',None,False))['reply']
  n=call('건조기 결제서 보내 주세요.');assert n.get('data') and L[u['unit']]['p']['price']==659840 and len(signs)==1
  put(1)
  assert call('결제서 다시 보내 주세요.').get('data')==n['data'] and len(signs)==1
  assert 'data' not in call('건조기 결제서 보내 주세요.','other')
  units.clear();assert 'data' not in call('건조기 결제서 보내 주세요.')
  return dict(ok=True,candidate_only=True,cases=['first_price','distinct_from_supply_targets','budget','ladder','economic_floor','wrong_grade','expired_evidence','unissued_quote_preserved','same_jwt_after_price_change','unit_lock','missing_stock'],logic_sha256=sha256(b).hexdigest())
 j=call('건조기 결제서 보내 주세요.').get('data');assert j and len(L)==len(signs)==1
 old=call('결제서 다시 보내 주세요.').get('data')==j
 q='건조기 서명이 확인 안 됩니다.';v=call(q);plain=call('서명이 확인 안 됩니다.',x=('problem',None,None,False));other=call(q,'other');paid=call('건조기 값을 이미 입금했는데 서명이 확인 안 됩니다.');units.clear();missing=call(q)
 return dict(ok=True,logic_sha256=sha256(b).hexdigest(),explicit_retry=old,signature_error_same=v.get('data')==j,signature_error_no_item=plain.get('data')==j,other_without_jwt='data' not in other,paid_deferred=paid.get('defer') is True,missing_without_jwt='data' not in missing,one_signature=len(signs)==1)