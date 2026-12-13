import base64,json,re
from pathlib import Path
from unittest.mock import patch
from logic import verify,HEAD

def test(run,kit):
 from eth_account import Account
 from eth_account.messages import encode_defunct
 g=run.__globals__;sizes=[len(Path(f).read_text()) for f in (g['__file__'],__file__)];assert sizes[0]<=10000 and sum(sizes)<=13500,sizes
 r=g['load']('talk_rules');C=dict(r['cases']);T=r['case10'];p=g['load']('policy');t=1795788000
 def unit(s,n,i,ret,c,cat='생활가전>소형'):
  return dict(sku=s,name=n,unit=i,list_price=ret,cost=c,category=cat,kind='goods',grade='A',supplied_at=t-600)
 v=unit('G59e3e5ff','LG 싸이킹 청소기','V',195010,118965);f=unit('G4e4eabdb','삼성 냉장고 298L','F',649000,412506);b=unit('G82f7c287','전기밥솥','B',42300,26743);w=unit('Ge4f2abc0','주전자','K',30430,16000,'주방용품>주전자');rows=[v,f,b];L={};logs=[];calls=[];acct=Account.create();enc=lambda b:base64.urlsafe_b64encode(b).decode().rstrip('=')
 class K:
  bad=False
  def token(self,r):return 'test'
  def sign_jwt(self,p,r):
   calls.append(p);s=enc(json.dumps(HEAD).encode())+'.'+enc(json.dumps(p).encode());return s+'.'+enc((Account.create() if self.bad else acct).sign_message(encode_defunct(text=s)).signature)
 k=K();M={}
 def ask(s,key='one',now=t,x=None):
  s=s.casefold();return g['decide'](None,k,r,p,M.setdefault(key,{}),L,now,x or g['fallback'](s,r),set(re.findall(g['S'],s)),'same',key,s)
 jwt=lambda y:y.get('data',{}).get('checkout_jwt');reg=lambda c,k:acct.address.lower()
 with patch.dict(g,dict(read=lambda *a,**kw:{'units':rows,'restock':dict(open=False,opens_at=t+600)},catalog=lambda c,s:next((u for u in [v,f,b,w] if u['sku'].lower()==s),None),reg=reg,save=lambda *a:None,add=lambda *a,**kw:logs.append((a,kw)))):
  assert '취급하지' in ask(C['scope'])['reply'] and not calls
  assert '649,000원' in ask(C['fridge'],key='f')['reply']
  for z in ('dryer','mattress'):assert '다음 입고 창' in ask(C[z],key=z)['reply']
  for z in ('ask','wait'):assert r['msg'][z]==ask(C['no_repeat'],key='new')['reply']
  for kind,s in r['case9']:
   y=ask(s,key=kind);assert y['reply'].endswith(r['faq_item']) and r['faq'][kind][1] in y['reply'] and not jwt(y),(kind,y)
  ask('청소기');j=jwt(ask(C['buy_dialect'],x=('buy','청소기',195010,True)));assert j and verify(j,calls[-1],reg(None,k))
  assert set(calls[-1])==set('item unit price task claim warranty_hours private'.split()) and calls[-1]['private'] is True
  assert jwt(ask(C['signature']))==j and jwt(ask(C['buy_previous']))==j
  for s in (T['short'],C['signature']):assert not jwt(ask(s,key='other'))
  assert not jwt(ask(T['short'],now=L['V']['expires_at']+1)) and len(calls)==1
  y=ask(C['fridge_buy']+T['combine'],key='f');jf=jwt(y);assert jf and y['reply'].endswith(r['faq_invoice']) and calls[-1]['price']==649000,y
  for kind,s in r['case9']:
   y=ask(s,key='f');assert jwt(y)==jf and r['faq'][kind][1] in y['reply'],y
  assert not jwt(ask(T['outside_context'],key='other'))
  for s in T['problems']:assert ask(s,key='f')=={'defer':True}
  y=ask(T['terms'],key='rice',x=('problem','밥솥',None,False));assert '42,300원' in y['reply'] and not jwt(y),y
  assert not jwt(ask(T['budget'],key='low'));assert not jwt(ask('밥솥 살 수 있나요?',key='question'))
  k.bad=True;assert not jwt(ask(T['rice_sku'],key='bad')) and 'B' not in L
  k.bad=False;y=ask(T['buy'],key='rice');assert jwt(y) and calls[-1]['unit']=='B' and r['faq']['warranty'][1] in y['reply'],y
  n=len(calls);rows.remove(b);assert not jwt(ask(T['rice_sku'],key='rice')) and len(calls)==n
  assert any(a==('journal',) and kw['text']==r['msg']['log_problem'] for a,kw in logs)
 return sizes
