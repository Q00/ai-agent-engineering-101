import base64,json,re
from pathlib import Path
from unittest.mock import patch
from logic import verify,HEAD

def test(run,kit):
 from eth_account import Account
 from eth_account.messages import encode_defunct
 g=run.__globals__;sizes=[len(Path(f).read_text()) for f in (g['__file__'],__file__)];assert sizes[0]<=10000 and sum(sizes)<=13500,sizes
 r=g['load']('talk_rules');C=dict(r['cases']);p=g['load']('policy');t=1795788000
 def unit(s,n,i,ret,c,cat='생활가전>소형'):
  return dict(sku=s,name=n,unit=i,list_price=ret,cost=c,category=cat,kind='goods',grade='A',supplied_at=t-600)
 v=unit('G59e3e5ff','LG 싸이킹 청소기','V',195010,118965);f=unit('G4e4eabdb','삼성 냉장고 298L','F',649000,412506);b=unit('G82f7c287','전기밥솥','B',42300,26743);w=unit('Ge4f2abc0','주전자','K',30430,16000,'주방용품>주전자');rows=[v,f,b];L={};logs=[];calls=[];acct=Account.create();enc=lambda b:base64.urlsafe_b64encode(b).decode().rstrip('=')
 class K:
  bad=False
  def token(self,r):return 'test'
  def sign_jwt(self,p,r):
   calls.append(p);s=enc(json.dumps(HEAD).encode())+'.'+enc(json.dumps(p).encode());return s+'.'+enc((Account.create() if self.bad else acct).sign_message(encode_defunct(text=s)).signature)
 k=K();M={}
 def ask(s,who='one',key='one',now=t):
  s=s.casefold();return g['decide'](None,k,r,p,M.setdefault(key,{}),L,now,g['fallback'](s,r),set(re.findall(g['S'],s)),who,key,s)
 jwt=lambda y:y.get('data',{}).get('checkout_jwt');reg=lambda c,k:acct.address.lower()
 with patch.dict(g,dict(read=lambda *a,**kw:{'units':rows,'restock':dict(open=False,opens_at=t+600)},catalog=lambda c,s:next(u for u in [v,f,b,w] if u['sku'].lower()==s),reg=reg,save=lambda *a:None,add=lambda *a,**kw:logs.append((a,kw)))):
  assert '취급하지' in ask(C['scope'])['reply'] and not calls
  assert '649,000원' in ask(C['fridge'],key='f')['reply']
  assert '42,300원' in ask(C['rice'],key='b')['reply']
  for z in ('dryer','mattress'):assert '다음 입고 창' in ask(C[z],key=z)['reply']
  assert r['msg']['ask']==ask(C['no_repeat'],key='new')['reply'];assert r['msg']['wait']==ask(C['no_repeat'],key='new')['reply']
  for kind,s in r['case9']:
   y=ask(s,key=kind);assert y['reply'].endswith(r['faq_item']) and r['faq'][kind][1] in y['reply'] and not jwt(y),(kind,y)
  ask('청소기');j=jwt(ask(C['buy_dialect']));assert j and verify(j,calls[-1],reg(None,k))
  assert set(calls[-1])==set('item unit price task claim warranty_hours private'.split()) and calls[-1]['private'] is True
  assert jwt(ask(C['signature']))==j and jwt(ask(C['buy_previous']))==j
  assert jwt(ask('청소기 사겠습니다',key='same'))==j
  assert not jwt(ask('청소기 사겠습니다',who='other',key='other'))
  assert not jwt(ask('청소기 사겠습니다',key='again',now=L['V']['expires_at']+1)) and len(calls)==1
  y=ask(C['fridge_buy']+'. 배송, 일정, 보증도 알려 주실 수 있나요?',key='f');jf=jwt(y)
  assert jf and y['reply'].endswith(r['faq_invoice']) and calls[-1]['price']==649000 and calls[-1]['unit']=='F',y['reply']
  for kind,s in r['case9']:
   y=ask(s,key='f');assert jwt(y)==jf and r['faq'][kind][1] in y['reply'] and y['reply'].endswith(r['faq_invoice']),(kind,y['reply'])
  assert ask('보증 기간인데 냉장고가 고장났어요. 환불해 주세요',key='f')=={'defer':True}
  assert not jwt(ask('냉장고 보증은요?',key='other')) and len(calls)==2
  assert not jwt(ask('G82f7c287 10,000원에 사겠습니다',key='low'))
  L.clear();ask('청소기',key='test2');j2=jwt(ask(C['buy_previous'],key='test2'));assert j2 and j!=j2
  k.bad=True;y=ask('G82f7c287 사겠습니다',key='bad');assert not jwt(y) and 'B' not in L and len(calls)==5 and r['msg']['jwt_error']==y['reply']
  assert any(a==('journal',) for a,_ in logs)
 return sizes
