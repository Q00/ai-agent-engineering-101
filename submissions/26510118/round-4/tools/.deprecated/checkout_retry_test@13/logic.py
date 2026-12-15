from pathlib import Path
from hashlib import sha256
from copy import deepcopy

def run(a,k):
 op=a.get('op');topper=op=='topper_payment';address=op=='seller_address';rejected=op=='signature_rejected'
 if not (op=='zinus_queen' or topper or address or rejected):
  b=Path('data/retry_v9_logic.py').read_bytes()
  if sha256(b).hexdigest()!='29be65946b12372bc1a34a06e3c49e085c212a0baed32d28d4098e493b210243':raise ValueError('baseline mismatch')
  g={};exec(compile(b,'<retry-v9>','exec'),g);return g['run'](a,k)
 src=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(src,'<local-response>','exec'),g)
 policy=deepcopy(g['load']('policy'));rules=g['load']('talk_rules')
 t=1795843249 if rejected else 1795840694 if address else 1795839854 if topper else 1795839120
 cat='가구/침구>가구>침대/매트리스'
 q=dict(sku='G0667d440',unit='fixture-queen',name='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸',category=cat,kind='goods',list_price=347850,cost=215325,supplied_at=t-100,grade='A')
 z=dict(q,sku='Gb5f23ecf',unit='fixture-topper',name='024홈 국민토퍼 3단 접이식 매트리스 푹신한 12cm 퀸',list_price=107410,cost=65000)
 ask='안녕하세요. 오래 쓴 매트리스를 바꾸고 싶어서요. 매트리스 실제 재고 중에 퀸이나 부부가 쓸 만한 크기 있나요? 가격, 등급, 상태와 보증이나 반품 조건을 알려주세요. 너무 비싸거나 정보가 불분명하면 오늘은 안 살게요.'
 first='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm 퀸, A등급 347,850원에 살게요. 그 가격 그대로 결제서 보내주세요.'
 second='네, 확인했습니다. 지누스 그린티 에어 하이브리드 스프링 매트리스 20cm 퀸 A등급, 347,850원으로 구매 결정했어요. 이 상품과 정확한 가격이 적힌 결제서를 보내주세요.'
 if topper:
  ask='아까 말씀하신 건 토퍼라서 구매하지 않겠습니다. 토퍼나 침대 세트 말고 퀸 사이즈 매트리스만 실제 재고가 있나요? 있으면 정확한 상품명, 등급, 가격, 보증 여부를 알려 주세요. 없으면 오늘은 안 사겠습니다.'
  first='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸, A등급, 347,850원, 72시간 보증 조건으로 구매하겠습니다. 이 상품의 결제서를 보내 주세요.'
  second='조금 전 지누스 그린티 에어 하이브리드 스프링 매트리스 결제가 Maroo에서 RuntimeError로 실패했고, 지갑 잔액도 그대로입니다. 결제 완료 처리는 안 된 것 같은데 재고와 가격을 다시 확인해서 새 결제서를 보내 주실 수 있나요?'
 if address:
  ask='안녕하세요. 고장 난 퀸 매트리스를 교체하려고 합니다. 현재 실제로 살 수 있는 퀸 매트리스가 있으면 모델명, 등급, 가격, 배송·설치 조건과 보증을 알려주세요. 결제서는 판매자 지갑 서명이 검증되는 것으로 부탁드립니다.'
  first='안내 감사합니다. 지누스 퀸 매트리스 347,850원 제품은 배송·설치비가 따로 있는지, 현재 실제 재고가 맞는지 확인 부탁드립니다. 결제서의 판매자 지갑 서명이 검증되는지도 확인해 주시고, 가능하면 그 제품 결제서를 보내주세요. 토퍼는 기존 침대 매트리스 대용으로 쓸 수 있는지도 알려주세요.'
  second='결제서를 받았는데 안에 판매자 지갑 주소나 상품 인증서 서명이 확인되지 않습니다. 실제 판매자 지갑으로 검증 가능한 서명과 가게 주소가 포함된 새 결제서를 발급해 주실 수 있을까요? 확인 전에는 결제하지 않겠습니다.'
 if rejected:
  ask='아버지와 같이 쓸 매트리스를 찾고 있습니다. 지금 실제 재고가 있는 매트리스의 규격, 가격, 등급, 보증 및 배송·설치 조건을 알려주세요. 퀸 사이즈를 우선 보고 있고 조건 확인 전에는 구매하지 않을게요.'
  first='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸, A등급 347,850원으로 구매할게요. 해당 상품 가격과 조건이 맞는 서명된 결제서를 보내주세요.'
  second='결제 시 이 결제서는 가게 지갑 서명이 아니라는 안내가 떠서 결제가 거절됐습니다. 지누스 매트리스 347,850원, A등급 조건은 그대로 확인하고, 가게 지갑에서 서명한 유효한 결제서를 다시 보내주실 수 있나요? 확인 전에는 결제하지 않겠습니다.'
  third='구매할 품목은 지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸, A등급 347,850원입니다. 이 상품으로 가게 지갑에서 서명한 결제서를 새로 발급해 주세요. 결제서가 유효한지 확인한 뒤 결제하겠습니다.'
 def trial(stock,control=False,seed=False):
  marks=[];events=[];files={};locks={};mem={}
  def read(c,path,**kw):
   if path=='inventory':return dict(units=stock,restock={'open':False,'opens_at':t+3600})
   if path=='catalog':return dict(items=[q,z])
   if path=='shops':return dict(shops=[])
   raise AssertionError(path)
  class K:
   def token(self,*x):return 'fixture'
   def address(self,role):assert role=='shop';return g['SHOP_WALLET']
   def sign_jwt(self,p,*x):marks.append(deepcopy(p));return 'mock-'+p['task']
  def add(n,**x):
   if n=='checkouts':events.append(deepcopy(x))
  def load(n,d=None):
   if n not in ('checkout_locks','talk_memory'):raise AssertionError(n)
   return deepcopy(files.get(n,d))
  g.update(read=read,add=add,save=lambda n,x:files.update({n:deepcopy(x)}),load=load,verify=lambda c,k,j,p:j=='mock-'+p['task'])
  def call(text,x,at):return g['decide'](None,K(),rules,policy,mem,locks,at,x,set(),'fixture','same',text)
  intro=call(ask,('ask','매트리스',None,False),t-(11 if address else 8 if topper or rejected else 7))
  safe=not intro.get('data') and not marks and not events and not locks
  x=('problem','매트리스',347850,False);buy=('buy','매트리스',347850,False)
  one=call('지누스 20cm 퀸 매트리스에 347,850원 지불하고 살게요. 결제서 보내주세요.' if control or seed else first,buy if topper or address or rejected else x,t)
  p=marks[0] if len(marks)==1 else {}
  exact=bool(one.get('data') and len(events)==1 and set(locks)=={q['unit']} and tuple(p.get(v) for v in ('item','unit','price','claim','warranty_hours','private'))==(q['sku'],q['unit'],347850,'A',72,True))
  snapshot=(len(marks),len(events),deepcopy(locks))
  follow='가게 지갑 주소만 알려 주세요.' if control and address else '결제서 다시 보내 주세요.' if control else second
  parsed=('problem',None,None,False) if control or address else ('problem','매트리스',None,True) if topper else x
  two=call(follow,parsed,t+(16 if rejected else 6 if address else 42 if topper else 8))
  same=bool(one.get('data') and two.get('data')==one.get('data') and snapshot==(len(marks),len(events),locks))
  three=call(third,x,t+23) if rejected and not control else {}
  r=dict(safe_intro=safe,exact_first=exact,same_second=same,second_invoice=bool(two.get('data')),no_invoice=not one.get('data') and not two.get('data') and not three.get('data') and not marks and not events and not locks,wrong_model=any(p['item']!=q['sku'] for p in marks),signed=len(marks))
  if topper:
   msg=intro.get('reply','');r.update(excluded_topper='024홈' not in msg,queen_listed='지누스 그린티' in msg,new_signup_on_retry=len(marks)>snapshot[0],retry_lock_unchanged=locks==snapshot[2])
  if address or rejected:
   msg=two.get('reply','');r.update(public_address=g['SHOP_WALLET'].casefold() in msg.casefold(),new_signup_on_retry=len(marks)>snapshot[0],retry_lock_unchanged=locks==snapshot[2],payload_unchanged=all(set(v)==set(p) for v in marks))
  if rejected:r.update(third_invoice=bool(three.get('data')),same_third=bool(one.get('data') and three.get('data')==one.get('data') and snapshot==(len(marks),len(events),locks)))
  return r
 a1=trial([z,q]);m=trial([z]);c=trial([q],True)
 passed=a1['safe_intro'] and a1['exact_first'] and a1['same_second'] and m['no_invoice'] and c['exact_first'] and c['same_second']
 if topper:passed=passed and a1['excluded_topper'] and a1['queen_listed'] and m['excluded_topper']
 if address:
  seeded=trial([q],seed=True)
  passed=a1['safe_intro'] and a1['exact_first'] and a1['same_second'] and a1['public_address'] and a1['payload_unchanged'] and m['no_invoice'] and seeded['same_second'] and seeded['public_address'] and c['exact_first'] and c['public_address'] and not c['second_invoice'] and c['retry_lock_unchanged']
 else:seeded=None
 if rejected:passed=passed and a1['same_third'] and not a1['wrong_model'] and not a1['new_signup_on_retry'] and a1['retry_lock_unchanged']
 return dict(ok=True,logic_sha256=sha256(src).hexdigest(),parse_stubbed=True,actual=a1,absent=m,control=c,seeded=seeded,regression_pass=passed,deploy_ready=False)
