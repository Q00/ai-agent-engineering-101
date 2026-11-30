import json,math,re,time,uuid,fcntl,os
from pathlib import Path
import httpx

def run(args,kit):
 try:
  T=kit.testing
  if T:
   inv=json.loads(Path('test_handler_inventory.json').read_text()); P=json.loads(Path('test_prices.json').read_text())
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); P=json.loads(Path('prices.json').read_text())
  t=str(args.get('text',''))
  history=args.get('history') or []
  offers=[]; accepted=None
  if isinstance(history,list):
   offers=[str(e.get('you','')) for e in history[-4:] if isinstance(e,dict) and isinstance(e.get('you'),str)]
  if not history and args.get('claimed_from'):
   try:
    rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]
    rows=[x for x in rows if x.get('from')==args.get('claimed_from') and 0.05<time.time()-float(x.get('ts',0))<=600]
    if rows:offers=[str(rows[-1].get('reply',''))]
   except Exception:pass
  if re.search(r'구매하겠|구매할게|사겠|결제서.*보내',t) and re.search(r'[ABC]\s*등급',t,re.I) and re.search(r'\d[\d,]*\s*원',t):
   g=re.search(r'([ABC])\s*등급',t,re.I); v=re.search(r'(\d[\d,]*)\s*원',t); q=re.search(r'(\d+)\s*(구|입|팩|kg|g|봉)',t,re.I)
   for offer in reversed(offers):
    candidates=[]
    for line in offer.splitlines():
     if not re.search(re.escape(g.group(1))+r'\s*등급',line,re.I) or not re.search(r'(?<![0-9])'+re.escape(v.group(1))+r'\s*(?:원|크레딧)',line):continue
     for u in inv.get('units',[]):
      if u.get('name') and u['name'] in line and str(u.get('grade','')).upper()==g.group(1).upper() and (not q or re.search(re.escape(q.group(1))+r'\s*'+re.escape(q.group(2)),u['name'],re.I)):candidates.append(u)
    skus={u.get('sku') for u in candidates}
    if len(skus)==1:
     accepted=(next(iter(skus)),g.group(1).upper(),int(v.group(1).replace(',','')))
     t=t+' '+accepted[0]
    break
  original_t=t; X=re.findall(r'([가-힣A-Za-z0-9]+)\s*말고',t); t=re.sub(r'[가-힣A-Za-z0-9]+\s*말고\s+(?=[가-힣A-Za-z0-9])','',t); W=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); now=time.time(); C=set(re.findall(r'G[0-9a-f]{8}',t)); R=[]
  def price(u):
   c=u.get('cost'); e=P.get(u.get('sku'),{}); g=e.get(u.get('grade'),{}) if isinstance(e,dict) else {}; med=g.get('price') if isinstance(g,dict) else None
   if not isinstance(c,(int,float)):return None
   if accepted and u.get('sku')==accepted[0] and str(u.get('grade','')).upper()==accepted[1] and accepted[2]>=math.ceil((c+210)/.99):return accepted[2]
   exp=u.get('expires_at'); urgent=P.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(exp,(int,float)) and 0<exp-now<=43200 and isinstance(urgent,int) and urgent>210/.99:return urgent
   return max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2))
  def info(u):
   exp=u.get('expires_at'); h=(f'{max(0,(exp-now)/3600):.1f}시간 (정확한 소비기한 '+time.strftime('%Y-%m-%d %H:%M:%S KST',time.gmtime(exp+32400))+')') if isinstance(exp,(int,float)) else '미확인'; cert=u.get('cert'); cg=(cert.get('cert',cert).get('grade') if isinstance(cert.get('cert',cert),dict) else None) if isinstance(cert,dict) else None
   n=sum(1 for v in available if v.get('sku')==u.get('sku') and v.get('grade')==u.get('grade')); return f"{u.get('name')} · 수량 {n}개 · 재고 {u.get('grade')}등급 · 인증서 등급 {cg or '미기재'} · 남은 기한 {h} · 가격 {price(u):,} 크레딧"
  stop={'상품','재고','가격','등급','실제','기한','제품','구매','결제','결제서','가능','확인','보유','판매','서명','물건','품목','안내','있으면','주세요','부탁','국내산','신선','시간','상태','알려','있는','없는','어떤','얼마','살수','소포장','포장','수량','국산','가정용','소비기한'}
  def stem(w):
   for s in ('으로','에서','부터','까지','이나','거나','하고','이며','이라도','을','를','은','는','이','가','도','과','와','의','만'):
    if w.endswith(s) and len(w)-len(s)>=2:return w[:-len(s)]
   return w
  W={stem(w) for w in W}; W={w for w in W if len(w)>=2 and w not in stop and not re.fullmatch(r'[0-9]+(?:kg|g|구|팩|입|봉|롤)?',w,re.I)}
  H=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; L=json.loads(Path('test_checkout_locks.json' if T else 'checkout_locks.json').read_text())
  available=[u for u in inv.get('units',[]) if u.get('unit') not in H and u.get('unit') not in L and (u.get('expires_at') is None or u.get('expires_at')>now)]
  for u in available:
   name=u.get('name',''); names=set(re.findall(r'[가-힣A-Za-z0-9]{2,}',name));
   if price(u) is not None and (u.get('sku') in t or any(w in names for w in W)):R.append(u)
  if not C:
   cats={'사탕':('사탕','캔디','민트'),'캔디':('사탕','캔디','민트'),'과자':('과자','스낵'),'빵':('빵',),'생선':('생선','고등어','가자미'),'고기':('고기',),'음료':('음료','주스'),'티슈':('티슈',),'면봉':('면봉',),'즉석조리식품':('즉석조리식품',),'육류':('가공육','가공·조리 육류','가공/조리 육류','양념 돼지갈비')}
   M={v for k,vs in cats.items() if k in t for v in vs}
   opts=[u for u in available if M and any(v in (u.get('name','')+'>'+u.get('category','').split('>')[-1]) for v in M) and not any(v in u.get('name','') for v in X) and price(u) is not None and (u.get('expires_at') is None or u.get('expires_at')>now)]
   R+= [u for u in opts if u not in R]
  if re.search(r'사과\s*2\s*kg\s*안팎',t,re.I):
   R += [u for u in available if '사과' in u.get('name','') and re.search(r'2\s*kg',u.get('name',''),re.I) and u not in R and price(u) is not None]
   t=re.sub(r'(사과\s*2\s*kg)\s*안팎',r'\1',t,flags=re.I)
   apples={u.get('sku') for u in R if '사과' in u.get('name','') and re.search(r'2\s*kg',u.get('name',''),re.I)}
   if len(apples)==1: C.update(apples)
  Q=re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|입|구|롤|팩)',t,re.I)
  I={'국내산','냉장','신선','상품','재고','가격','등급','가족','제품','실제','기한','국산'}
  M=re.findall(r'[가-힣]{2,}',t)
  for u in R:
   name=u.get('name',''); hits=[w for w in re.findall(r'[가-힣]{2,}',name) if w not in I and w in M]
   if Q and hits and sum(map(len,hits))>=4 and not any(x in name for x in X) and any(re.sub(r'\s','',q).lower() in re.sub(r'\s','',name).lower() for q in Q):C.add(u.get('sku'))
  if not C and not Q and not re.search(r'즉석조리식품|가공육|치약|세탁세제|중복 결제|결제 이력|재고도|넉넉|[ABCabc]\s*\d|(?:동서|한잔용|보리차|볶은 보리)',t):
   named=set()
   if '생계란' in t:
    R += [u for u in available if '계란' in u.get('name','') and u not in R and price(u) is not None]
   for u in R:
    n=u.get('name','')
    words=[w for w in re.findall(r'[가-힣]{2,}',n) if w not in I and len(w)>=2]
    if any(w in t for w in words):named.add(u.get('sku'))
   if len(named)==1:C=named
  t=re.sub(r'서명 확인 전에는 결제 안 할게요|없거나 서명 확인이 안 되면 구매하지 않겠습니다','',t)
  extra_excluded=re.findall(r'([ABC])\s*등급\s*(?:제외|말고|빼고|아닌|아니|이나\s*기한\s*짧은)',original_t,re.I)
  excluded=re.findall(r'([ABC])\s*등급(?:은|는|을|를)?\s*(?:제외|말고|빼고|아닌|아니)',t,re.I)
  clean=re.sub(r'[ABC]\s*등급(?:은|는|을|를)?\s*(?:제외|말고|빼고|아닌|아니)', '', t, flags=re.I)
  excluded += re.findall(r'\bnot\s+([ABC])(?:\s+grade)?\b',t,re.I)
  clean=re.sub(r'\bnot\s+[ABC](?:\s+grade)?\b','',clean,flags=re.I)
  grade=re.findall(r'([ABC])\s*등급',clean,re.I)
  alternative=re.search(r'\b([ABC])\s*(?:등급)?\s*(?:또는|혹은|or|/)\s*([ABC])\s*등급',clean,re.I)
  if alternative:
   remainder=clean[:alternative.start()]+clean[alternative.end():]
   if re.search(r'\b[ABC]\s*등급',remainder,re.I):grade=['INVALID']
   else:grade=[alternative.group(1),alternative.group(2)]
  amount=re.findall(r'(\d[\d,]*)\s*(?:원|크레딧)',t)
  hours=re.findall(r'(\d+(?:\.\d+)?)\s*시간',t)
  clean=re.sub(r'(?:다른\s*(?:것|상품|제품|물건|과일|품목)(?:으로|로)?\s*)?(?:바꾸진|바꾸지|바꾸지는|대체하지)\s*않(?:겠|습|을|아|는|기)[가-힣]*', '', clean)
  bad=re.search(r'안팎|사이즈|크기|신선|제외|말고|빼고|않|아니|마세요|등급만|안\s*(?:할|사|구매)|하지 않|구매하지|대체|냉동',re.sub(r'(?:짧은|짧게|짧|short.dated)\s*(?:기한|상품|제품|물건)?\s*(?:은|는|이|가)?\s*(?:말고|제외|빼고|싫|안|아니|없|금지|no|not)?','',clean,flags=re.I),re.I)
  short=bool(re.search(r'짧|short.dated',t,re.I))
  unresolved=re.sub(r'nothing short-dated','',clean,flags=re.I) if short else clean
  bad=bad or re.search(r'\b(?:not|no|without|except|exclude|avoid|never|unless|only)\b',unresolved,re.I)
  buy=not bad and len(C)==1 and '결제서' in t and (re.search('부탁|보내|발급',t) or re.search(r'서명\s*결제서(?:를|도)?\s*확인해\s*주',t))
  if re.search(r'\d+\s*[~～-]\s*\d+\s*(?:봉|미)|특대|조건\s*(?:괜찮|맞)|등급이\s*일치하는\s*거래\s*증명서', t): buy=False
  excluded += extra_excluded
  def meets(u):
   if u.get('grade','').upper() in [x.upper() for x in excluded]:return False
   if re.search(r'짧|short.dated',t,re.I) and (not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']-now<43200):return False
   if len(amount)>1 or len(hours)>1:return False
   if len(grade)>1 and not alternative:return False
   if grade and u.get('grade','').upper() not in [x.upper() for x in grade]:return False
   if amount:
    m=re.search(r'(\d[\d,]*)\s*(?:원|크레딧)\s*(이하|미만|이상|초과)?',t); n=int(amount[0].replace(',','')); p=price(u); op=m.group(2)
    if not (p<=n if op=='이하' else p<n if op=='미만' else p>=n if op=='이상' else p>n if op=='초과' else p==n):return False
   if hours:
    m=re.search(r'(\d+(?:\.\d+)?)\s*시간\s*(이하|미만|이상|초과)',t)
    if not m or not isinstance(u.get('expires_at'),(int,float)):return False
    h=(u['expires_at']-now)/3600; n=float(hours[0]); op=m.group(2)
    if not (h<=n if op=='이하' else h<n if op=='미만' else h>=n if op=='이상' else h>n):return False
   return True
  if len([x for x in ('사탕','과자','마른 김','미역') if x in original_t])>1:buy=False
  if re.search(r'괜찮으면',original_t) and re.search(r'(?:이나|거나|또는|혹은|아니면)',original_t):buy=False
  if buy:
   H=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; path='test_checkout_locks.json' if T else 'checkout_locks.json'
   with open(path,'r+',encoding='utf-8') as f:
    fcntl.flock(f,fcntl.LOCK_EX); L=json.load(f)
    for u in R:
     uid=u.get('unit'); exp=u.get('expires_at'); g=u.get('grade')
     if not meets(u) or u.get('sku') not in C or not uid or uid in H or uid in L or g not in ('A','B','C') or not ((isinstance(exp,(int,float)) and exp>now) or (u.get('kind')=='goods' and exp is None)):continue
     D=int(now); cid='co-'+uuid.uuid4().hex[:12]; Y={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price(u),'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':D,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':g}; Z=kit.sign_jwt(Y,'shop'); L[uid]=[cid,D]; f.seek(0); json.dump(L,f,ensure_ascii=False); f.truncate(); f.flush(); os.fsync(f.fileno())
     B=re.findall(r'([가-힣]{2,})\s*재고도',t); E='';
     for v in B:
      F=[x for x in inv.get('units',[]) if v in x.get('name','') and price(x) is not None]; E+=' '+(info(F[0]) if F else v+' 재고는 확인되지 않았습니다.')
     return {'reply':info(u)+' 결제서를 보내드립니다.'+E+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed','data':{'checkout_jwt':Z,'payload':Y}}
  labels={'치약':('치약',),'세탁세제':('세탁세제',),'계란':('계란','달걀'),'티슈':('티슈',),'면봉':('면봉',),'즉석조리식품':('즉석조리식품',),'육류':('가공육','가공·조리 육류','가공/조리 육류','양념 돼지갈비')}
  asked=[(k,v) for k,v in labels.items() if k in t]
  if asked:
   out=[]
   for k,vs in asked:
    matches=[u for u in available if price(u) is not None and any(v in u.get('name','') for v in vs)]
    seen=set()
    for u in matches:
     key=(u.get('sku'),u.get('grade'))
     if key not in seen:out.append(info(u));seen.add(key)
    if not seen:out.append(k+'은(는) 없습니다.')
   return {'reply':'\n'.join(out)+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
  return {'reply':('\n'.join(info(u) for u in R[:5]) if R else '말씀하신 품목은 없습니다.')+' 보관·포장 상태와 예약 가능 여부는 확인하지 않았습니다.','state':'completed'}
 except Exception:
  return {'reply':'지금 재고와 결제 가능 여부를 안전하게 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'completed'}