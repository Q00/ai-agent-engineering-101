from pathlib import Path
from copy import deepcopy
from hashlib import sha256
import re

def run(a,k):
 if a not in ({},{'op':'competition'}):raise ValueError('invalid op')
 src=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(src,'<local-response>','exec'),g)
 p=deepcopy(g['load']('policy'));r=g['load']('talk_rules');t=1795831609;s='G84e88e11';uid='fixture-dryer';u=dict(sku=s,unit=uid,name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443821,supplied_at=t-10,grade='A');units=[u];mem={};locks={};signs=[]
 def read(c,path,**kw):
  if path=='inventory':return dict(units=units,restock={'open':True})
  if path=='catalog':return dict(items=units)
  if path=='shops':return dict(shops=[])
  raise AssertionError(path)
 class K:
  def token(self,*a):return 'fixture'
  def sign_jwt(self,p,*a):signs.append(deepcopy(p));return 'mock-'+p['task']
 g.update(read=read,add=lambda *a,**kw:None,save=lambda *a:None,verify=lambda c,k,j,p:j=='mock-'+p['task'])
 def call(text,key='same',x=('problem','건조기',None,False)):
  return g['decide'](None,K(),r,p,mem.setdefault(key,{}),locks,t,x,set(),'fixture',key,text)
 buy='건조기 결제서 보내 주세요.';retry='결제서 다시 보내 주세요.';err='서명이 확인 안 됩니다.';plain=('problem',None,None,False)
 def amount(x):
  m=re.search(r'([0-9][0-9,]*)원',x.get('reply',x.get('text','')));return int(m[1].replace(',','')) if m else None
 if not a:
  j=call(buy).get('data');assert j and len(signs)==1
  v=call(retry).get('data')==j;named=call('건조기 '+err).get('data')==j;unnamed=call(err,x=plain).get('data')==j;other=call(err,'other',plain);paid=call('입금했는데 '+err,x=plain);units.clear();missing=call(err,x=plain)
  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),explicit_retry=v,signature_error_same=named,signature_error_no_item=unnamed,other_without_jwt='data' not in other,paid_deferred=paid.get('defer') is True,missing_without_jwt='data' not in missing,sign_count=len(signs))
 pub={};exec(compile(Path('tools/shop_publicity/logic.py').read_bytes(),'<local-publicity>','exec'),pub)
 def post():return amount(pub['make']({'units':units},s,p,r['categories'],{},[],t))
 ask=lambda key:amount(call('건조기 있나요?',key,('ask','건조기',None,False)))
 initial={'consult':ask('inquiry'),'forum':post()};j=call(buy).get('data');assert j and len(signs)==1
 initial['jwt']=signs[0]['price'];base=g['bounds'];lo,hi=base(u,p,t);candidate=659840
 def bounds(v,p,t):
  b=base(v,p,t)
  return (b[0],max(b[0],min(b[1],candidate))) if b and v['sku']==s and v['grade']=='A' else b
 g['bounds']=bounds
 before=deepcopy(locks);res=call(retry);dup=call(buy,'other');old_ok=res.get('data')==j and amount(res)==initial['jwt'] and locks==before and len(signs)==1 and not dup.get('data')
 # Simulate a separate free unit; never remove a real lock.
 units[:]=[dict(u,unit='fixture-dryer-new')]
 trial={'consult':ask('new-inquiry'),'forum':post()};new=call(buy,'new-buyer').get('data');trial['jwt']=signs[-1]['price'] if new and len(signs)==2 else None
 return dict(ok=True,initial=initial,candidate=trial,baseline_pass=len(set(initial.values()))==1 and initial['jwt']==hi,candidate_response_pass=trial['consult']==trial['jwt']==candidate and lo<=candidate<=hi,candidate_forum_pass=trial['forum']==candidate,existing_lock_pass=old_ok,real_file_race_tested=False,deploy_ready=False)
