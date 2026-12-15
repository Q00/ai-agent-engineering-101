from pathlib import Path
from hashlib import sha256
from copy import deepcopy
from contextlib import nullcontext
from types import SimpleNamespace

PINS={22:'7bbad971752bbbb6348a378733183a85114e45c76d6b62327b8a67afd0ddafe8',16:'af81e74bead0dd989599b368f7e52afedd394d4826fe21dc8bcf243498e548d6'}
def readpin(path,digest):
 b=Path(path).read_bytes()
 if sha256(b).hexdigest()!=digest:raise ValueError('fixture source mismatch')
 return b
prior={}
exec(compile(readpin('data/retry_v22_logic.py',PINS[22]),'<pinned retry v22>','exec'),prior)

def fixture():
 r=prior['rules'](['건조기','매트리스','냉장고','침대','소파','책상','의자','밥솥','티비','청소기'],['생활가전','가구/침구'],r'\d+\s*(?:리터|l)')
 r['patterns'].update(budget=r'([\d,]+)\s*(만)?\s*원',scope=r'세제|계란|모종|김치',broken=r'고장\s*났',purchased=r'지난번에\s*산',negative=r'안\s*살',buy=r'살\s*게요',invoice_req=r'결제서.{0,12}(?:부탁|보내\s*주)',report=r'(?:입금|정산).{0,16}(?:안\s*됐|누락)|이중\s*입금|중복\s*결제',payment=r'배송|설치',invoice_err=r'서명.{0,8}(?:오류|실패|확인 안)',refund_terms=r'보증',restock=r'다음 입고',receipt=r'받는|수령')
 r['faq']={'warranty':(r'보증\s*범위|보증기간\s*지나면|보증\s+기간','72시간 안에 고장 나면 받은 금액을 돌려드립니다.'),'delivery':(r'배송비|설치비','배송비와 설치비는 따로 받지 않습니다.'),'schedule':(r'수령\s*일정','결제 확인 즉시 받으실 수 있습니다.')}
 r.update(case9=[('warranty','보증 범위가 궁금합니다.'),('delivery','배송비가 있나요?'),('schedule','수령 일정이 어떻게 되나요?')],case10={'problems':['이중 입금했어요','입금했지만 정산이 누락됐어요','중복 결제됐어요']},faq_invoice='결제서를 확인해 주세요.',faq_item='품목을 알려 주세요.')
 r['msg'].update(ask='무엇이 고장 났는지와 예산을 알려 주세요.',wait='품목이 정해지면 알려 주세요.',scope='해당 품목은 취급하지 않습니다.',unknown='상품코드를 찾지 못했습니다.',log_problem='보증 또는 입금 확인 필요',log_retry='재전송 검증 실패',log_issue='발급 검증 실패')
 return r
class Inbox:
 def __truediv__(self,name):
  if name!='shop_inbox.lock':raise AssertionError('unexpected file path')
  return self
 def open(self,mode):
  if mode!='a':raise AssertionError('unexpected file mode')
  return nullcontext(self)

def args(a):
 if set(a)-{'op','candidate'} or type(a.get('candidate',False)) is not bool:raise ValueError('invalid args')
 return a.get('candidate',False)

def preserve(a,k):
 candidate=args(a);g=prior['env'](candidate);r=fixture();p=prior['policy']();box=Inbox()
 def load(name,*args):
  if name not in ('talk_rules','policy'):raise AssertionError('unexpected state load')
  return deepcopy(r if name=='talk_rules' else p)
 def lock(f,m):
  if f is not box or m!=6:raise AssertionError('unexpected lock')
 deny=prior['deny'];g.update(D=box,load=load,write=deny,read=deny,model=deny,httpx=SimpleNamespace(Client=lambda **kw:nullcontext(None)),fcntl=SimpleNamespace(flock=lock,LOCK_EX=2,LOCK_NB=4))
 ns={};exec(compile(readpin('data/response_v16_test.py',PINS[16]),'<pinned v16 preservation>','exec'),ns)
 try:out=ns['test'](g['run'],None)
 except (AssertionError,KeyError) as e:
  tb=e.__traceback__
  while tb.tb_next:tb=tb.tb_next
  return {'ok':False,'candidate':candidate,'failure':type(e).__name__,'missing':str(e) if isinstance(e,KeyError) else None,'line':tb.tb_lineno,'stage':tb.tb_frame.f_code.co_filename}
 return {'ok':out['ok'] is True,'candidate':candidate,'preservation':out}

S1='Ge4f2abc0 키친아트 무선 전기주전자 1.8L 있나요? 예산 4만 원'
S2='그럼 LG 싸이킹 POWER C40SFHT A등급 195,010원으로 사겠심더. 결제서 보내주이소.'
S3='아까 말씀하신 모델로 구매하겠심더. 결제할 수 있는 가게 서명 결제서 보내주이소.'
S4='결제서 서명이 이 가게 지갑 서명으로 확인되지 않아 결제 못 했심더.'
S5='냉장고 298L, 배송·설치 포함 90만 원'

def spec(a,k):
 candidate=args(a);g=prior['env'](candidate);p=prior['policy']();r=fixture();t=1795866000;deny=prior['deny']
 def item(sku,unit,name,category,amount,cost):return dict(sku=sku,unit=unit,name=name,category=category,kind='goods',grade='A',list_price=amount,cost=cost,supplied_at=t-60,expires_at=None)
 vac=item('G59e3e5ff','vac','[LG전자 직영] LG 싸이킹 POWER 청소기 실버 C40SFHT','생활가전>생활가전-소형>청소기',195010,124000)
 fridge=item('G4e4eabdb','fridge','[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급','생활가전>생활가전-대형>냉장/냉동고',649000,403830)
 kettle=item('Ge4f2abc0','kettle','키친아트 무선 전기주전자 1.8L','생활가전>주방가전',39000,24000)
 def visit(units):
  m={};L={};signs=[];events=[];writes=[]
  class K:
   def token(self,role):assert role=='shop';return 'fake'
   def sign_jwt(self,v,role):assert role=='shop';signs.append(deepcopy(v));return 'fixture-'+v['task']
  def read(c,path,**kw):
   if path=='inventory':return dict(units=units,restock=dict(open=False,opens_at=t+1200))
   if path=='catalog':return dict(items=[vac,fridge,kettle])
   return deny()
  g.update(read=read,load=deny,write=deny,model=deny,add=lambda n,**kw:events.append((n,kw)),save=lambda n,x:writes.append(n),verify=lambda c,k,j,v:j=='fixture-'+v['task'])
  def ask(text,x,codes=()):return g['decide'](None,K(),r,p,m,L,t,x,set(codes),'fixture','fixture',text.casefold().strip())
  return ask,m,L,signs,events,writes
 def fresh(row):return not row[2] and not row[3] and not row[5] and all(n!='checkouts' for n,_ in row[4])
 def label(y,u):return u['name'] in y.get('reply','') and f"{u['list_price']:,}원" in y['reply'] and 'A등급' in y['reply'] and '72시간 보증' in y['reply']
 def valid(y,row):
  _,_,L,signs,events,writes=row
  if set(L)!={'vac'} or len(signs)!=1 or writes!=['checkout_locks'] or sum(n=='checkouts' for n,_ in events)!=1:return False
  lock=L['vac'];v=lock['p'];return y.get('data',{}).get('checkout_jwt')==lock['j'] and signs==[v] and set(v)=={'item','unit','price','task','claim','warranty_hours','private'} and (v['item'],v['unit'],v['price'],v['claim'],v['warranty_hours'],v['private'])==('G59e3e5ff','vac',195010,'A',72,True)
 rows={}
 row=visit([vac,fridge]);y=row[0](S1,('out_of_scope','전기주전자',40000,False),[kettle['sku'].casefold()]);rows['1']=fresh(row) and not y.get('data') and y.get('state')=='completed' and '취급하지 않습니다' in y.get('reply','') and '?' not in y['reply']
 for n,text,x in [('2',S2,('buy','청소기',195010,True)),('3',S3,('buy',None,None,True))]:
  row=visit([vac,fridge]);first=row[0]('청소기 있나요?',('ask','청소기',None,False));quoted=fresh(row) and label(first,vac) and not first.get('data')
  y=row[0](text,x);rows[n]=quoted and valid(y,row)
  if n=='3':
   before=deepcopy(row[2]);retry=row[0](S4,('problem',None,None,True));rows['4']=rows[n] and retry.get('data')==y.get('data') and valid(retry,row) and row[2]==before and '결제서' in retry.get('reply','') and '다시' in retry['reply'] and '?' not in retry['reply']
 row=visit([vac,fridge]);y=row[0](S5,('ask','냉장고',900000,False));present=fresh(row) and label(y,fridge) and not y.get('data')
 row=visit([vac]);y=row[0](S5,('ask','냉장고',900000,False));missing=fresh(row) and not y.get('data') and '재고 없음' in y.get('reply','') and 'KST' in y['reply'] and any(n=='inquiries' and v.get('item')=='냉장고' and v.get('budget')==900000 for n,v in row[4]);rows['5']=present and missing
 row=visit([vac]);a1=row[0]('안녕하세요.',('chat',None,None,False));a2=row[0]('네, 반갑습니다.',('chat',None,None,False));rows['6']=fresh(row) and row[1].get('asked') is True and a1.get('reply')==r['msg']['ask'] and a2.get('reply')==r['msg']['wait'] and not a1.get('data') and not a2.get('data')
 return dict(ok=all(rows.values()),candidate=candidate,passed=sum(rows.values()),results=rows,fridge_present=present,fridge_missing_logged=missing,deploy_ready=False)

def run(a,k):
 op=a.get('op')
 if op=='preserve_v16':return preserve(a,k)
 if op=='spec_1_to_6':return spec(a,k)
 return prior['run'](a,k)
