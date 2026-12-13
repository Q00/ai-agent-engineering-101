from pathlib import Path
from hashlib import sha256

def run(a,k):
 if a:raise ValueError('no args')
 b=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(b,'<local-response-regression>','exec'),g)
 r=g['load']('talk_rules');p=g['load']('policy');t=1795790000
 u=dict(sku='G84e88e11',unit='test-dryer',name='삼성 건조기 DV90TA040TE 9kg',category='생활가전>건조기',kind='goods',list_price=767250,cost=443643,supplied_at=t-10,grade='A');units=[u];m={};L={};signs=[]
 g.update(read=lambda c,x,**kw:{'units':units,'restock':{'open':True}} if x=='inventory' else {'items':units},add=lambda *a,**kw:None,save=lambda *a:None,verify=lambda c,k,j,p:j==p['task'])
 class K:
  def token(self,*a):return 'fixture'
  def sign_jwt(self,p,*a):signs.append(p['task']);return p['task']
 def call(s,key='same',x=('problem','건조기',None,False)):
  return g['decide'](None,K(),r,p,m if key=='same' else {},L,t,x,set(),'fixture',key,s)
 j=call('건조기 결제서 보내 주세요.').get('data');assert j and len(L)==len(signs)==1
 old=call('결제서 다시 보내 주세요.').get('data')==j
 q='건조기 서명이 확인 안 됩니다.';v=call(q);plain=call('서명이 확인 안 됩니다.',x=('problem',None,None,False));other=call(q,'other');paid=call('건조기 값을 이미 입금했는데 서명이 확인 안 됩니다.');units.clear();missing=call(q)
 return dict(ok=True,logic_sha256=sha256(b).hexdigest(),explicit_retry=old,signature_error_same=v.get('data')==j,signature_error_no_item=plain.get('data')==j,other_without_jwt='data' not in other,paid_deferred=paid.get('defer') is True,missing_without_jwt='data' not in missing,one_signature=len(signs)==1)