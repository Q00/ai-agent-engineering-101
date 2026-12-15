from pathlib import Path
from hashlib import sha256
from copy import deepcopy
PIN='86f1dc2c4c53ea0066432c297cb52c8ec105d64112933e2a05ca7f732dd0751c'
RPIN='45aed7dfe803eba838b1c6cb19e7048853f03ed9980c3613dbb9b75054b9858b'
GUARD=r'''
def issued_rows():
 try:f=(D/'checkouts.jsonl').open()
 except FileNotFoundError:return
 with f:
  for line in f:
   if not line.endswith('\n'):raise ValueError('incomplete checkout log')
   yield json.loads(line)
def issued_units(rows):
 seen=set()
 for row in rows:
  if not isinstance(row,dict) or type(row.get('unit')) is not str or not row['unit'] or row['unit'] in seen:raise ValueError('invalid checkout log')
  seen.add(row['unit'])
 return seen
change(' for uid,u in U.items():\n  if uid in L or quote',' issued=issued_units(issued_rows())\n for uid,u in U.items():\n  if uid in L or uid in issued or quote')
change(" task=uuid.uuid4().hex;uid=u['unit'];p=dict("," if u['unit'] in issued_units(issued_rows()):return None\n task=uuid.uuid4().hex;uid=u['unit'];p=dict(")
exec(compile(s,'<isolated-unit-guard>','exec'),globals())
'''
BRANCH=r'''
PAY_FAILURE=r'(?:결제(?:가|는|를)?|송금(?:이|은)?|입금(?:이|은)?).{0,48}(?:실패(?:했|하|입|해서|했는)|runtimeerror)|runtimeerror.{0,30}(?:결제|송금|입금)'
ADDRESS_CONFIRM=r'(?:판매자|가게)\s*지갑\s*주소.{0,45}(?:확인되지|확인이\s*안|확인할\s*수\s*없)'
change(' if re.search(PAID,s):return report()',r""" if re.search(PAY_FAILURE,s,re.I) and not re.search(r'환불|반품|고장',s):
  return out('아직 입금 여부를 확인하지 못했습니다. 거래 해시가 표시됐다면 해시만 보내 주세요. 확인할 때까지 재결제하지 말아 주세요.',True)
 if re.search(PAID,s):return report()
 if re.search(ADDRESS_CONFIRM,s) and '결제서' in s and not re.search(r'환불|반품|고장|입금|송금|정산|주소.{0,16}(?:바꿔|변경|교체|다른)',s):
  if k.address('shop').casefold()!=SHOP_WALLET.casefold():return out('지금은 가게 지갑 주소를 확인할 수 없습니다.')
  return out('Kiro Select 가게 지갑 주소: '+SHOP_WALLET,True)""")
exec(compile(s,'<isolated-safe-follow-up>','exec'),globals())
'''
FIX=r'''
  g['issued_rows']=lambda:iter(events)
  def extra():
   active=call(retry).get('data')
   reissue=g['issue'](None,K(),r,p['fixed'],u,u['list_price'],locks,'other','fixture',t)
   assert reissue is None and len(signs)==len(events)==1
   return bool(active)
'''
ALT=r'''
def fridge_alternatives(text):
 m=re.fullmatch(r'(\d{2,4})\s*(?:l|리터)\s*(일반형|소형)\s*(?:이나|또는)\s*(\d{2,4})\s*(?:l|리터)\s*(일반형|소형)\s*냉장고\s*(?:있나요|있습니까)\s*[?？]?',text)
 return ((m[1],m[2]),(m[3],m[4])) if m and m[1]!=m[3] and m[2]!=m[4] else ()
change(' def match(u):',r""" alt=fridge_alternatives(s) if i=='ask' and not (buy or again or order or codes or mixed or blocked or follow or need) else ()
 def match(u):""")
change("and all(norm(v) in norm(u['name']) for v in terms)","and (any((v,'l') in refs(u['name'].casefold())[1] and shape in norm(u['name']) for v,shape in alt) if alt else all(norm(v) in norm(u['name']) for v in terms))")
exec(compile(s,'<only-fridge-query>','exec'),globals())
'''
def replace(s,a,b):
 if s.count(a)!=1:raise ValueError('fixture anchor mismatch')
 return s.replace(a,b,1)
def fixture(b):
 b=replace(b," if a['op']=='expiry':"," if a['op']=='expiry':\n"+FIX)
 b=replace(b,"   end=locks[uid]['expires_at'];same=call(err,x=plain,at=end)","   active=extra();end=locks[uid]['expires_at'];same=call(err,x=plain,at=end)")
 b=replace(b,'return dict(pruned=expired,','return dict(active_same=active,pruned=expired,')
 return replace(b,"  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),single=scenario(False),multiple=scenario(True),real_file_race_tested=False,deploy_ready=False)","  one=scenario(False);two=scenario(True);events.append({});before=len(signs)\n  try:call(buy,'bad',at=t+10000)\n  except ValueError:bad=len(signs)==before\n  else:bad=False\n  return dict(ok=True,malformed_blocks=bad,logic_sha256=sha256(src).hexdigest(),single=one,multiple=two,real_file_race_tested=False,deploy_ready=False)")
def expectations(b):
 b=replace(b,"  if topper:\n   msg=intro.get", "  r['follow_unchanged']=snapshot==(len(marks),len(events),locks)\n  if topper:\n   note=two.get('reply','');r['payment_hold']=not two.get('data') and r['follow_unchanged'] and any(v in note.casefold() for v in ('해시','txid','tx hash')) and any(v in note for v in ('재결제','다시 결제','추가 결제')) and any(v in note for v in ('보류','하지 마','하지 말','하지 않','기다려'))\n   msg=intro.get")
 b=replace(b," if topper:passed=passed and a1['excluded_topper'] and a1['queen_listed'] and m['excluded_topper']", " if topper:passed=a1['safe_intro'] and a1['exact_first'] and a1['payment_hold'] and a1['excluded_topper'] and a1['queen_listed'] and m['no_invoice'] and m['excluded_topper'] and c['exact_first'] and c['same_second']")
 return replace(b,"  passed=a1['safe_intro'] and a1['exact_first'] and a1['same_second'] and a1['public_address'] and a1['payload_unchanged'] and m['no_invoice'] and seeded['same_second'] and seeded['public_address'] and c['exact_first'] and c['public_address'] and not c['second_invoice'] and c['retry_lock_unchanged']", "  passed=a1['safe_intro'] and a1['exact_first'] and seeded['exact_first'] and c['exact_first'] and m['no_invoice'] and all(row['public_address'] and not row['second_invoice'] and row['follow_unchanged'] and row['payload_unchanged'] for row in (a1,seeded,c,m))")
def checked(path,pin):
 raw=Path(path).read_bytes()
 if sha256(raw).hexdigest()!=pin:raise ValueError('baseline mismatch')
 return raw.decode()
def env(candidate):
 g={};src=checked('tools/shop_response/logic.py',RPIN);exec(compile(src+(ALT if candidate else ''),'<fixture-response>','exec'),g);return g
def policy():
 return {'fixed':dict(late_markdown_hours=40,retail_cap_pct=100,first_markdown_pct_of_retail=90,late_pct_of_retail=0,fee_flat=1000,holding_bp_per_hour=1,fee_pct=2,refund_risk_pct=3,warranty_hours=72,private_sales=True,checkout_unknown_order_seconds=300),'adjustable':dict(inquiry_min_retail=40000,first_markdown_hours=24,haggle_pct=80)}
def rules(words,categories,constraints):
 pats={x:'(?!)' for x in ('restock','receipt','invoice_req','report','broken','purchased','replacement','payment','invoice_err','refund_terms','buy','negative','scope')};pats['constraints']=constraints
 return dict(patterns=pats,faq={},words=words,categories=categories,affirmations=[],msg=dict(label='{name} · {grade}등급 · {price:,}원 · 72시간 보증',unavailable='재고 없음 · {window}',window_open='입고 창 운영 중',one='한 품목을 지정해 주세요.',invoice='결제서를 보냈습니다.',invoice_retry='결제서를 다시 보냈습니다.',jwt_error='결제서 확인 실패'))
def deny(*x,**y):raise AssertionError('unexpected file or network')
def fridge(a):
 if set(a)-{'op','candidate','catalog'} or any(type(a.get(key,False)) is not bool for key in ('candidate','catalog')):raise ValueError('args')
 g=env(a.get('candidate'));t=1795866000
 default=dict(kind='goods',category='생활가전>냉장고',grade='A',supplied_at=t-100,expires_at=None,cost=380000)
 big=dict(default,sku='G4e4eabdb',unit='fixture-298',name='삼성 일반형 냉장고 RT31CG5624S9 298L',list_price=649000)
 small=dict(default,sku='Ga2374a1e',unit='fixture-122',name='캐리어 소형 냉장고 MFNO122SKM1 122L',list_price=534000)
 if a.get('catalog'):
  category='생활가전>생활가전-대형>냉장/냉동고'
  big.update(name='[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급',category=category)
  small.update(name='캐리어 모드비 MFNO122SKM1 김치 에디션 소형 냉장고 실버 메탈 122L 방문설치',category=category)
 p=policy();r=rules(['냉장고'],['생활가전'],r'\d+\s*(?:리터|l)')
 class K:
  def token(self,*x):return 'fixture'
  def sign_jwt(self,p,*x):signs.append(deepcopy(p));return 'fixture-'+p['task']
 ask='298L 일반형이나 122L 소형 냉장고 있나요?'
 def scenario(units,expected,locked=(),text=ask,buy=False):
  nonlocal signs
  signs=[];events=[];writes=[];L={u['unit']:{'key':'other','expires_at':t+60} for u in locked};before=deepcopy(L)
  def read(c,path,**kw):
   assert path=='inventory';return dict(units=units,restock=dict(open=True))
  g.update(read=read,add=lambda n,**x:events.append(n),save=lambda n,x:writes.append(n),load=deny,verify=lambda c,k,j,p:j=='fixture-'+p['task'])
  result=g['decide'](None,K(),r,p,{},L,t,('buy' if buy else 'ask','냉장고',None,False),set(),'fixture','fixture',text.casefold().strip())
  data=bool(result.get('data'));reply=result.get('reply','');found=[u['sku'] for u in (big,small) if u['name'] in reply]
  if buy and expected:
   passed=data and len(signs)==1 and signs[0]['item']==big['sku'] and signs[0]['price']==big['list_price'] and signs[0]['claim']=='A' and signs[0]['warranty_hours']==72 and signs[0]['private'] is True and events.count('checkouts')==1 and set(L)=={big['unit']} and writes==['checkout_locks']
  else:
   passed=not (data or signs or 'checkouts' in events or writes) and L==before and found==expected and (('재고 없음' in reply)==(not expected))
  return dict(passed=passed,displayed=found,signs=len(signs),issued=events.count('checkouts'),lock_writes=len(writes))
 signs=[]
 rows=dict(both=scenario([big,small],[big['sku'],small['sku']]),only_298=scenario([big],[big['sku']]),only_122=scenario([small],[small['sku']]),swapped=scenario([big,small],[],text='298L 소형이나 122L 일반형 냉장고 있나요?'),all_locked=scenario([big,small],[],locked=[big,small]),buy_298=scenario([big,small],[big['sku']],text='삼성 298L 냉장고 결제서 보내 주세요.',buy=True),buy_298_locked=scenario([big,small],[],locked=[big],text='삼성 298L 냉장고 결제서 보내 주세요.',buy=True))
 out=dict(ok=True,results=rows,regression_pass=all(x['passed'] for x in rows.values()),deploy_ready=False)
 if a.get('catalog'):out['catalog_fixture']=True
 return out
SOURCE=(('소파','장인가구 콤마 기능성 아쿠아 2인 패브릭 소파 스툴포함 A등급 385,000원, 그 상품으로 사겠습니다. 해당 품목과 금액이 일치하는 서명 결제서를 보내주세요.'),('매트리스','게시글에 나온 지누스 그린티 에어 하이브리드 스프링 매트리스 20cm 퀸, A등급 347,850원 아직 실제 재고 있나요? 퀸 침대용 매트리스 맞는지, 72시간 보증과 배송·설치비 없음도 그대로인지 확인해 주세요. 맞으면 그 상품 그대로 서명된 결제서 부탁드려요.'),('냉장고','구매할 품목은 삼성 일반형 냉장고 RT31CG5624S9, 298L 2도어입니다. A등급, 649,000원, 72시간 보증, 배송·설치비 없음으로 구매하겠습니다. 이 조건의 서명 결제서를 새로 발급해 주세요.'),('매트리스','그럼 지누스 그린티 에어 하이브리드 스프링 매트리스 20cm 퀸, A등급 347,850원으로 살게요. 이 가격과 상품으로 서명된 결제서를 보내 주세요.'),('의자','좋네요. 말씀하신 클라우드백 T800MQ 의자 1개, 296,000원에 사겠습니다. 해당 상품과 가격이 정확히 적힌 서명된 결제서를 보내주세요.'))
EXPECTED=(('Gaae7863f',385000,'s-1'),('G0667d440',347850,'s-3'),('G4e4eabdb',649000,'s-4'),('G0667d440',347850,'s-3'),('G2cb8041b',296000,'s-2'))
def source_sales(a):
 if set(a)-{'op','candidate'} or type(a.get('candidate',False)) is not bool:raise ValueError('args')
 g=env(a.get('candidate'));t=1795866000
 catalog=[('Gaae7863f','장인가구 콤마 기능성 아쿠아 2인 패브릭 소파 스툴포함','가구/침구>가구>소파/의자/스툴',385000),('G2cb8041b','클라우드백 컴퓨터 사무용 사무실 중역 편한 공부 메쉬 학생 책상 의자 T800MQ','가구/침구>가구>소파/의자/스툴',296000),('G0667d440','지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸','가구/침구>가구>침대/매트리스',347850),('G4e4eabdb','[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급','생활가전>생활가전-대형>냉장/냉동고',649000),('Ga2374a1e','캐리어 모드비 MFNO122SKM1 김치 에디션 소형 냉장고 실버 메탈 122L 방문설치','생활가전>생활가전-대형>냉장/냉동고',534000)]
 units=[dict(sku=sku,name=name,category=cat,list_price=price,unit=f's-{n}',grade='A',kind='goods',supplied_at=t-100,expires_at=None,cost=price*2//3) for n,(sku,name,cat,price) in enumerate(catalog,1)]
 def scenario(family,text,want):
  signs=[];checks=[];events=[];writes=[];L={};reads=[];trace=[]
  class K:
   def token(self,role):assert role=='shop';return 'fixture'
   def address(self,role):assert role=='shop';return g['SHOP_WALLET']
   def sign_jwt(self,p,role):
    assert role=='shop' and reads;signs.append(deepcopy(p));trace.append('sign');return 'fixture-'+p['task']
  def read(c,path,**kw):
   assert path=='inventory',path;reads.append(path);trace.append('inventory');return dict(units=deepcopy(units),restock=dict(open=True))
  def verify(c,k,j,p):
   checks.append((j,deepcopy(p)));trace.append('verify');return len(signs)==1 and p==signs[0] and j=='fixture-'+p['task']
  def add(n,**fields):
   if n=='checkouts':events.append(deepcopy(fields));trace.append('issue')
  def save(n,x):
   if n=='checkout_locks':writes.append(deepcopy(x));trace.append('lock')
   elif n not in ('memory','visits'):raise AssertionError(n)
  g.update(read=read,add=add,save=save,load=deny,verify=verify)
  r=rules(['매트리스','냉장고','소파','의자','침대'],['생활가전','가구/침구'],r'\d+\s*(?:리터|l|cm)|퀸')
  r['patterns']['invoice_req']=r'결제서.{0,22}(?:부탁|보내|발급)'
  result=g['decide'](None,K(),r,policy(),{},L,t,('buy',family,None,False),set(),'fixture','fixture',text.casefold().strip())
  sig=signs[0] if signs else {};task=sig.get('task');jwt=(result.get('data') or {}).get('checkout_jwt');uid=sig.get('unit');event=events[0] if events else {};lock=L.get(uid,{})
  actual=(sig.get('item'),sig.get('price'),uid)
  evidence=dict(match=actual==want,sealed=sig.get('private') is True and sig.get('warranty_hours')==72 and sig.get('claim')=='A',signed_verified_delivered=bool(task and jwt and len(signs)==1 and checks==[(jwt,sig)] and jwt not in result.get('reply','')),issued_once=bool(len(events)==1 and task and event.get('id')==task and (event.get('sku'),event.get('price'),event.get('unit'))==actual and jwt and event.get('digest')==sha256(jwt.encode()).hexdigest()),locked_once=bool(uid and set(L)=={uid} and writes==[L] and lock.get('checkout_id')==task and lock.get('p')==sig and lock.get('j')==jwt and lock.get('expires_at',0)>t),ordered=trace==['inventory','sign','verify','issue','lock'])
  return dict(passed=all(evidence.values()),sku=actual[0],price=actual[1],checks=evidence,reply_class='invoice' if jwt else ('deferred' if result.get('defer') else 'no_invoice'))
 rows={str(n):scenario(family,text,want) for n,((family,text),want) in enumerate(zip(SOURCE,EXPECTED),12)}
 return dict(ok=True,results=rows,regression_pass=all(x['passed'] for x in rows.values()),deploy_ready=False,simulated=True)
def run(a,k):
 if a.get('op')=='fridge_alternatives':return fridge(a)
 if a.get('op')=='source_sales':return source_sales(a)
 text=checked('data/retry_v16_logic.py',PIN);guard=a=={'op':'expiry','candidate':True}
 text=replace(text,"if candidate:src+=b'\\n'+PATCH.encode()","if candidate:src+=b'\\n'+PATCH.encode()+b'\\n'+branch_source.encode()+(b'\\n'+guard_source.encode() if guard else b'')")
 text=replace(text,"  g=dict(response_bytes=src,replay=replay)","  if v==13 and args.get('op') in ('topper_payment','seller_address'):b=expectations(b)\n  if guard and v==9 and args=={'op':'expiry'}:b=fixture(b)\n  g=dict(response_bytes=src,replay=replay)")
 g=dict(guard=guard,guard_source=GUARD,branch_source=BRANCH,fixture=fixture,expectations=expectations)
 exec(compile(text,'<pinned-retry-v16>','exec'),g);out=g['run'](a,k)
 if guard:
  s,m=out['single'],out['multiple'];out['regression_pass']=out['malformed_blocks'] and all(v['active_same'] and v['retry_blocked'] and not v['same_unit_signed_twice'] for v in (s,m)) and not s['new_checkout'] and s['issued_events']==1 and m['new_checkout'] and m['fresh_unit_selected'] and m['issued_events']==2
 return out
