from pathlib import Path
from copy import deepcopy
from hashlib import sha256
import re

def run(a,k):
 if a not in ({},{'op':'competition'},{'op':'expiry'},{'op':'samsung_298'}):raise ValueError('invalid op')
 src=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(src,'<local-response>','exec'),g)
 p=deepcopy(g['load']('policy'));r=g['load']('talk_rules');t=1795831609;s='G84e88e11';uid='fixture-dryer';u=dict(sku=s,unit=uid,name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443821,supplied_at=t-10,grade='A');units=[u];mem={};locks={};signs=[];files={};events=[]
 def read(c,path,**kw):
  if path=='inventory':return dict(units=units,restock={'open':True,'opens_at':t+3600})
  if path=='catalog':return dict(items=units)
  if path=='shops':return dict(shops=[])
  raise AssertionError(path)
 class K:
  def token(self,*a):return 'fixture'
  def sign_jwt(self,p,*a):signs.append(deepcopy(p));return 'mock-'+p['task']
 def add(n,**x):
  if n=='checkouts':events.append(deepcopy(x))
 def save(n,x):files[n]=deepcopy(x)
 def load(n,d=None):
  if n not in ('checkout_locks','talk_memory'):raise AssertionError(n)
  return deepcopy(files.get(n,d))
 g.update(read=read,add=add,save=save,load=load,verify=lambda c,k,j,p:j=='mock-'+p['task'])
 def call(text,key='same',x=('problem','건조기',None,False),at=t):
  return g['decide'](None,K(),r,p,mem.setdefault(key,{}),locks,at,x,set(),'fixture',key,text)
 buy='건조기 결제서 보내 주세요.';retry='결제서 다시 보내 주세요.';err='서명이 확인 안 됩니다.';plain=('problem',None,None,False)
 def amount(x):
  m=re.search(r'([0-9][0-9,]*)원',x.get('reply',x.get('text','')));return int(m[1].replace(',','')) if m else None
 if not a:
  j=call(buy).get('data');assert j and len(signs)==1
  v=call(retry).get('data')==j;named=call('건조기 '+err).get('data')==j;unnamed=call(err,x=plain).get('data')==j;other=call(err,'other',plain);paid=call('입금했는데 '+err,x=plain);end=locks[uid]['expires_at'];expired=call(err,x=plain,at=end);units.clear();missing=call(err,x=plain)
  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),explicit_retry=v,signature_error_same=named,signature_error_no_item=unnamed,other_without_jwt='data' not in other,paid_deferred=paid.get('defer') is True,missing_without_jwt='data' not in missing,expired_without_jwt='data' not in expired,sign_count=len(signs))
 if a['op']=='samsung_298':
  t=1795837274
  target=dict(u,sku='G4e4eabdb',unit='fixture-298',name='[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급',category='생활가전>생활가전-대형>냉장/냉동고',list_price=649000,cost=479608,supplied_at=1795831356)
  other=dict(target,sku='Ga2374a1e',unit='fixture-122',name='캐리어 모드비 MFNO122SKM1 김치 에디션 소형 냉장고 실버 메탈 122L 방문설치',list_price=534000,cost=348063,supplied_at=1795796679)
  ask='집 냉장고가 오래돼 소리 나서 바꿀까 하는데, 지금 살 수 있는 냉장고 있습니까? 용량, 가격, 등급이나 상태, 배송·설치 조건이랑 보증도 알려주이소. 세탁세제도 혹시 있으면 재고와 값 알려주시고예.'
  actual='122리터는 작고 삼성 298리터 쪽이 낫겠네예. 그 제품 실제 상태와 배송·설치비 추가 없는지, 설치 일정이랑 72시간 보증 조건 확인해 주이소. 조건 그대로면 결제서 부탁합니다.'
  positive='삼성 298리터 냉장고 결제서 보내 주세요.'
  def scenario(stock,text,parse):
   mem.clear();locks.clear();signs.clear();events.clear();files.clear();units[:]=stock
   initial=call(ask,x=('ask','냉장고',None,False),at=t-11);assert not signs and not initial.get('data')
   response=call(text,x=parse,at=t)
   selected=signs[0].get('item') if len(signs)==1 else None
   valid=bool(response.get('data') and selected==target['sku'] and len(events)==1 and set(locks)=={target['unit']} and signs[0].get('claim')=='A' and signs[0].get('warranty_hours')==72 and signs[0].get('private') is True and 0<signs[0]['price']<=target['list_price'])
   return dict(expected_target_invoice=valid,no_invoice=not response.get('data') and not signs and not events and not locks,wrong_model=any(z.get('item')!=target['sku'] for z in signs),sign_count=len(signs))
  parsed=('problem','냉장고',None,False)
  observed=scenario([other,target],actual,parsed);missing=scenario([other],actual,parsed);control=scenario([other,target],positive,parsed)
  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),parse_stubbed=True,actual_words=observed,target_absent=missing,positive_control=control,regression_pass=observed['expected_target_invoice'] and missing['no_invoice'] and control['expected_target_invoice'],deploy_ready=False)
 if a['op']=='expiry':
  def scenario(second):
   mem.clear();locks.clear();signs.clear();events.clear();files.clear();units[:]=[u]
   if second:units.append(dict(u,unit=uid+'-fresh'))
   assert call(buy).get('data') and len(signs)==len(events)==1 and signs[0]['unit']==uid
   end=locks[uid]['expires_at'];same=call(err,x=plain,at=end)
   locks2,expired,test_removed=g['prune'](end);assert expired==1 and not test_removed and not locks2 and len(events)==1
   locks.clear();locks.update(locks2);other=call(buy,'other',at=end)
   return dict(pruned=expired,retry_blocked=not same.get('data'),new_checkout=bool(other.get('data')),same_unit_signed_twice=sum(z['unit']==uid for z in signs)>1,fresh_unit_selected=bool(second and any(z['unit']==uid+'-fresh' for z in signs)),issued_events=len(events))
  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),single=scenario(False),multiple=scenario(True),real_file_race_tested=False,deploy_ready=False)
 pub={};exec(compile(Path('tools/shop_publicity/logic.py').read_bytes(),'<local-publicity>','exec'),pub)
 def post(at=t):return amount(pub['make']({'units':units},s,p,r['categories'],{},[],at))
 ask=lambda key:amount(call('건조기 있나요?',key,('ask','건조기',None,False)))
 initial={'consult':ask('inquiry'),'forum':post()};j=call(buy).get('data');assert j and len(signs)==1
 initial['jwt']=signs[0]['price'];base=g['bounds'];lo,hi=base(u,p,t);candidate=659840;old_forum=pub['first_price']
 def shared(v,policy,at):
  b=base(v,policy,at)
  if not b:return None
  low,high=b
  return (low,max(low,min(high,candidate))) if v['sku']==s and v['grade']=='A' else b
 def headline(v,policy,at):
  b=shared(v,policy,at);return b[1] if b else None
 g['bounds']=shared
 before=deepcopy(locks);res=call(retry);dup=call(buy,'other');old_ok=res.get('data')==j and amount(res)==initial['jwt'] and locks==before and len(signs)==1 and not dup.get('data')
 units[:]=[dict(u,unit='fixture-dryer-new')]
 split={'consult':ask('split-inquiry'),'forum':post()}
 pub['first_price']=headline
 trial={'consult':ask('new-inquiry'),'forum':post()};new=call(buy,'new-buyer').get('data');trial['jwt']=signs[-1]['price'] if new and len(signs)==2 else None
 ages=[0,3599,86399,86400,143999,144000,172800];matrix=[]
 for age in ages:
  for row in [u,dict(u,sku='Gabcdef01'),dict(u,grade='B'),dict(u,cost=u['list_price']),dict(u,supplied_at=t+age+1)]:
   at=t+age;b=base(row,p,at);v=shared(row,p,at);prev=old_forum(row,p,at);matrix.append(prev==(b[1] if b else None) and ((v is None) if b is None else b[0]==v[0]<=v[1]<=b[1]) and (row['sku']==s and row['grade']=='A' or b==v))
 return dict(ok=True,initial=initial,split=split,candidate=trial,baseline_pass=len(set(initial.values()))==1 and initial['jwt']==hi,shared_price_pass=trial['consult']==trial['forum']==trial['jwt']==candidate and lo<=candidate<=hi,existing_lock_pass=old_ok,boundary_pass=all(matrix),boundary_cases=len(matrix),real_file_race_tested=False,deploy_ready=False)
