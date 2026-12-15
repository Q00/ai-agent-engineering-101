from pathlib import Path
from hashlib import sha256
from copy import deepcopy

def run(a,k):
 if a!={'op':'zinus_queen'}:
  b=Path('data/retry_v9_logic.py').read_bytes()
  if sha256(b).hexdigest()!='29be65946b12372bc1a34a06e3c49e085c212a0baed32d28d4098e493b210243':raise ValueError('baseline mismatch')
  g={};exec(compile(b,'<retry-v9>','exec'),g);return g['run'](a,k)
 src=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(src,'<local-response>','exec'),g)
 policy=deepcopy(g['load']('policy'));rules=g['load']('talk_rules')
 t=1795839120;cat='가구/침구>가구>침대/매트리스'
 q=dict(sku='G0667d440',unit='fixture-queen',name='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸',category=cat,kind='goods',list_price=347850,cost=215325,supplied_at=t-100,grade='A')
 z=dict(q,sku='Gb5f23ecf',unit='fixture-topper',name='024홈 국민토퍼 3단 접이식 매트리스 푹신한 12cm 퀸',list_price=107410,cost=65000)
 ask='안녕하세요. 오래 쓴 매트리스를 바꾸고 싶어서요. 매트리스 실제 재고 중에 퀸이나 부부가 쓸 만한 크기 있나요? 가격, 등급, 상태와 보증이나 반품 조건을 알려주세요. 너무 비싸거나 정보가 불분명하면 오늘은 안 살게요.'
 first='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm 퀸, A등급 347,850원에 살게요. 그 가격 그대로 결제서 보내주세요.'
 second='네, 확인했습니다. 지누스 그린티 에어 하이브리드 스프링 매트리스 20cm 퀸 A등급, 347,850원으로 구매 결정했어요. 이 상품과 정확한 가격이 적힌 결제서를 보내주세요.'
 def trial(stock,control=False):
  marks=[];events=[];files={};locks={};mem={}
  def read(c,path,**kw):
   if path=='inventory':return dict(units=stock,restock={'open':False,'opens_at':t+3600})
   if path=='catalog':return dict(items=[q,z])
   if path=='shops':return dict(shops=[])
   raise AssertionError(path)
  class K:
   def token(self,*x):return 'fixture'
   def sign_jwt(self,p,*x):marks.append(deepcopy(p));return 'mock-'+p['task']
  def add(n,**x):
   if n=='checkouts':events.append(deepcopy(x))
  def load(n,d=None):
   if n not in ('checkout_locks','talk_memory'):raise AssertionError(n)
   return deepcopy(files.get(n,d))
  g.update(read=read,add=add,save=lambda n,x:files.update({n:deepcopy(x)}),load=load,verify=lambda c,k,j,p:j=='mock-'+p['task'])
  def call(text,x,at):return g['decide'](None,K(),rules,policy,mem,locks,at,x,set(),'fixture','same',text)
  intro=call(ask,('ask','매트리스',None,False),t-7)
  safe=not intro.get('data') and not marks and not events and not locks
  x=('problem','매트리스',347850,False)
  one=call('지누스 20cm 퀸 매트리스에 347,850원 지불하고 살게요. 결제서 보내주세요.' if control else first,x,t)
  p=marks[0] if len(marks)==1 else {}
  exact=bool(one.get('data') and len(events)==1 and set(locks)=={q['unit']} and tuple(p.get(k) for k in ('item','unit','price','claim','warranty_hours','private'))==(q['sku'],q['unit'],347850,'A',72,True))
  snapshot=(len(marks),len(events),deepcopy(locks))
  two=call('결제서 다시 보내 주세요.' if control else second,('problem',None,None,False) if control else x,t+8)
  same=bool(one.get('data') and two.get('data')==one.get('data') and snapshot==(len(marks),len(events),locks))
  return dict(safe_intro=safe,exact_first=exact,same_second=same,second_invoice=bool(two.get('data')),no_invoice=not one.get('data') and not two.get('data') and not marks and not events and not locks,wrong_model=any(p['item']!=q['sku'] for p in marks),signed=len(marks))
 a=trial([z,q]);m=trial([z]);c=trial([q],True)
 return dict(ok=True,logic_sha256=sha256(src).hexdigest(),parse_stubbed=True,actual=a,absent=m,control=c,regression_pass=a['safe_intro'] and a['exact_first'] and a['same_second'] and m['no_invoice'] and c['exact_first'] and c['same_second'],deploy_ready=False)
