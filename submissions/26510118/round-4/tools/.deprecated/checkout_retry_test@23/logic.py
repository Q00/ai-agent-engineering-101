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
 r['msg'].update(ask='필요한 품목을 알려 주세요.',wait='품목이 정해지면 알려 주세요.',scope='해당 품목은 취급하지 않습니다.',unknown='상품코드를 찾지 못했습니다.',log_problem='보증 또는 입금 확인 필요',log_retry='재전송 검증 실패',log_issue='발급 검증 실패')
 return r

class Inbox:
 def __truediv__(self,name):
  if name!='shop_inbox.lock':raise AssertionError('unexpected file path')
  return self
 def open(self,mode):
  if mode!='a':raise AssertionError('unexpected file mode')
  return nullcontext(self)

def preserve(a,k):
 if set(a)-{'op','candidate'} or type(a.get('candidate',False)) is not bool:raise ValueError('invalid args')
 g=prior['env'](a.get('candidate',False));r=fixture();p=prior['policy']();box=Inbox()
 def load(name,*args):
  if name not in ('talk_rules','policy'):raise AssertionError('unexpected state load')
  return deepcopy(r if name=='talk_rules' else p)
 def lock(f,m):
  if f is not box or m!=6:raise AssertionError('unexpected lock')
 deny=prior['deny'];g.update(D=box,load=load,write=deny,read=deny,model=deny,httpx=SimpleNamespace(Client=lambda **kw:nullcontext(None)),fcntl=SimpleNamespace(flock=lock,LOCK_EX=2,LOCK_NB=4))
 ns={};exec(compile(readpin('data/response_v16_test.py',PINS[16]),'<pinned v16 preservation>','exec'),ns)
 try:
  out=ns['test'](g['run'],None)
 except (AssertionError,KeyError) as e:
  tb=e.__traceback__
  while tb.tb_next:tb=tb.tb_next
  return {'ok':False,'candidate':a.get('candidate',False),'failure':type(e).__name__,'missing':str(e) if isinstance(e,KeyError) else None,'line':tb.tb_lineno,'stage':tb.tb_frame.f_code.co_filename}
 return {'ok':out['ok'] is True,'candidate':a.get('candidate',False),'preservation':out}

def run(a,k):
 return preserve(a,k) if a.get('op')=='preserve_v16' else prior['run'](a,k)
