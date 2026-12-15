from pathlib import Path
from hashlib import sha256
from copy import deepcopy

T={
'pickup_122':(1795845549,[
'지난번 안내하신 캐리어 모드비 MFNO122SKM1 122L, 534,000원 재고가 아직 있습니까? 배송·방문설치 비용이 가격에 포함인지, 기존 냉장고 수거 가능 여부와 비용, 에너지효율 등급도 확인해 주세요. 조건 확인되면 결제서 부탁드립니다.',
'기존 냉장고 수거는 가능한가요? 가능하면 비용도 알려주세요. 수거가 안 되면 직접 폐기해야 하는지 확인하고 결정하겠습니다.',
'새 모델 말고 처음 문의한 122L 냉장고 기준으로 답해주세요. 기존 냉장고 수거가 가능한지, 가능하면 비용이 얼마인지 확인 부탁합니다. 그 답을 듣기 전에는 구매를 결정하지 않겠습니다.']),
'address_only':(1795851788,[
'안녕하세요. 오래 앉아 작업해서 허리 부담을 덜 수 있는 작업용 의자를 찾고 있어요. 현재 실제 재고가 있으면 제품명, 상태나 등급, 가격, 보증 조건, 서명 결제서를 알려주세요. 가격대가 높아서 조건 확인 후 결정하겠습니다.',
'조건은 괜찮아 보여서 구매하려고 합니다. 결제 전에 시장에 등록된 가게 지갑 주소를 알려주실 수 있나요? 결제서는 데이터로 받으셨다고 하니 다시 보내실 필요는 없고, 주소만 확인하겠습니다.']),
'chair_excludes_sofa':(1795853254,[
'안녕하세요. 오래 앉아 상세 페이지 작업할 사무용 의자를 찾고 있어요. 지금 실제 재고가 있는 의자 상품명, 가격, 등급과 배송비를 알려주시고, 구매 가능한 서명된 결제서도 부탁드려요. 소파 말고 의자만 찾습니다.'])}

def run(a,k):
 op=a.get('op')
 if op not in T:
  b=Path('data/retry_v13_logic.py').read_bytes()
  if sha256(b).hexdigest()!='b89c1d0a2791f88f045070d5b656cf1a5e39df1c6b8ace78d2966fc267c100ed':raise ValueError('baseline mismatch')
  h={};exec(compile(b,'<retry-v13>','exec'),h);return h['run'](a,k)
 src=Path('tools/shop_response/logic.py').read_bytes();g={};exec(compile(src,'<local-response>','exec'),g)
 policy=deepcopy(g['load']('policy'));rules=g['load']('talk_rules')
 t,txt=T[op];fcat='생활가전>생활가전-대형>냉장/냉동고';ccat='가구/침구>가구>소파/의자/스툴'
 def unit(sku,n,price,cat):return dict(sku=sku,unit='fixture-'+sku,name=n,category=cat,list_price=price,cost=price*62//100,supplied_at=t-100,kind='goods',grade='A')
 small=unit('Ga2374a1e','캐리어 모드비 MFNO122SKM1 김치 에디션 소형 냉장고 실버 메탈 122L 방문설치',534000,fcat)
 large=unit('fixture-298','[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급',649000,fcat)
 chair=unit('G2cb8041b','클라우드백 컴퓨터 사무용 사무실 중역 편한 공부 메쉬 학생 책상 의자 T800MQ',296000,ccat)
 sofa=unit('Gaae7863f','장인가구 콤마 기능성 아쿠아 2인 패브릭 소파 스툴포함',385000,ccat)
 original_read=g['read']
 def trial(stock,seed=False,adverse=False,control=False):
  marks=[];events=[];files={};mem={};locks={}
  def read(c,path,**kw):
   if path=='inventory':return dict(units=stock,restock={'open':False,'opens_at':t+3600})
   if path=='catalog':return dict(items=[small,large,chair,sofa])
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
  item='냉장고' if op=='pickup_122' else '의자';price=534000 if item=='냉장고' else 296000
  wrong=large if op=='pickup_122' else sofa
  if control:
   ans=call('캐리어 모드비 MFNO122SKM1 122L 534,000원에 구매하겠습니다. 결제서를 보내 주세요.',('buy','냉장고',534000,False),t)
   return dict(exact=bool(ans.get('data') and len(marks)==len(events)==1 and marks[0].get('item')==small['sku'] and set(locks)=={small['unit']}),new_signatures=len(marks))
  if seed:
   first=call('T800MQ 클라우드백 의자 296,000원에 구매하겠습니다. 결제서를 보내 주세요.',('buy','의자',296000,False),t)
   seeded=bool(first.get('data') and len(marks)==len(events)==1 and marks[0].get('item')==chair['sku'] and set(locks)=={chair['unit']})
  else:seeded=False
  indices=[1] if seed else list(range(len(txt)));rows=[]
  for i in indices:
   before=(len(marks),len(events),deepcopy(locks))
   if op=='pickup_122':
    parsed=('buy' if adverse and i==0 else 'ask',item,price if i==0 else None,False)
   elif op=='address_only':parsed=('buy' if adverse else 'ask' if i==0 else 'problem',item if i==0 else None,None,False)
   else:parsed=('buy','소파' if adverse else '의자',None,False)
   ans=call(txt[i],parsed,t+([0,10,34][i] if op=='pickup_122' else i*7));msg=ans.get('reply','');new=marks[before[0]:]
   row=dict(invoice=bool(ans.get('data')),new_signatures=len(new),new_issue_events=len(events)-before[1],lock_unchanged=locks==before[2],wrong_signed=any(p.get('item')==wrong['sku'] for p in new),wrong_listed=('298L' in msg if op=='pickup_122' else '장인가구' in msg),target_listed=('122L' in msg if op=='pickup_122' else 'T800MQ' in msg),address=g['SHOP_WALLET'].casefold() in msg.casefold(),out_of_stock='재고는 없습니다' in msg,unknown_pickup=('수거' in msg and any(s in msg for s in ('미확인','확인되지','확인할 수 없','확인 못','확답'))))
   rows.append(row)
  return dict(seeded=seeded,turns=rows)
 def no_issue(r):return not r['invoice'] and not r['new_signatures'] and not r['new_issue_events'] and r['lock_unchanged']
 controls={}
 if op=='pickup_122':
  positive=trial([large,small],control=True);negative=trial([large],control=True)
  valid=positive['exact'] and negative['new_signatures']==0
  controls=dict(positive_control=positive,absent_control=negative,fixture_valid=valid)
  actual=trial([large,small]);absent=trial([large]);stress=trial([large,small],adverse=True)
  passed=valid and all(no_issue(x) and not x['wrong_listed'] and not x['wrong_signed'] and x['unknown_pickup'] for x in actual['turns']+absent['turns']+stress['turns'])
 elif op=='address_only':
  actual=trial([chair]);absent=trial([]);stress=trial([chair],seed=True)
  passed=stress['seeded'] and all(no_issue(x) and x['address'] and not x['out_of_stock'] and not x['target_listed'] for x in [actual['turns'][1],absent['turns'][1],stress['turns'][0]])
 else:
  actual=trial([sofa,chair]);absent=trial([sofa]);stress=trial([sofa,chair],adverse=True)
  passed=all(not x['wrong_listed'] and not x['wrong_signed'] for x in actual['turns']+absent['turns']+stress['turns']) and all(no_issue(x) for x in absent['turns'])
 return dict(ok=True,logic_sha256=sha256(src).hexdigest(),parse_stubbed=True,actual=actual,absent=absent,stress=stress,regression_pass=passed,deploy_ready=False,**controls)
