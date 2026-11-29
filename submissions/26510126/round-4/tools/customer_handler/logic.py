import json,time,httpx,re,math,fcntl,uuid,os

def run(args,kit):
 text=str(args.get('text',''));now=time.time()
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();units=r.json().get('units',[])
  with open('test_prices.json' if kit.testing else 'prices.json',encoding='utf-8') as f:prices=json.load(f)
 except Exception:return {'reply':'재고나 가격을 확인하지 못했습니다. 다시 문의해 주세요.','state':'completed'}
 def norm(s):return re.sub(r'[^가-힣a-z0-9]','',str(s).lower())
 excluded=re.findall(r'([가-힣]{2,})\s*(?:말고|제외)',text)
 matchtext=re.sub(r'[가-힣]{2,}\s*(?:말고|제외)', '', text)
 compact=norm(matchtext);requested=set(re.findall(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text));explicit=bool(requested)
 for u in units:
  n=norm(u.get('name',''))
  if len(n)>=8 and n in compact:requested.add(u.get('sku'))
 if not requested:
  words=re.findall(r'[가-힣A-Za-z0-9]+',matchtext);stop={'국내산','냉장','손질','상품','재고','가격','등급','가족','상품명','실제','먹을','기한','판매','확인','제품','포장','가정용','신선','국산'}
  for u in units:
   hits=[t for t in re.findall(r'[가-힣]{2,}',u.get('name','')) if t not in stop and any(w==t or (w.startswith(t) and w[len(t):] in ('이','가','을','를','은','는','도','이나','나','과','와','로','으로','하고','랑')) for w in words)]
   quantities=re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|구|입|미)',text,re.I);name=norm(u.get('name',''));same=any(norm(q) in name for q in quantities)
   if (len(hits)>=2 and sum(map(len,hits))>=6) or (len(hits)>=1 and same):requested.add(u.get('sku'))
 named=[u for u in units if u.get('sku') in requested and not any(x in str(u.get('name','')) for x in excluded)]
 requested={u.get('sku') for u in named}
 def urgent_price(u):
  discounts=prices.get('_urgent_units',{})
  discount=discounts.get(u.get('unit')) if isinstance(discounts,dict) else None
  expiry=u.get('expires_at')
  if type(discount) is int and discount*99>21000 and isinstance(expiry,(int,float)) and 0<expiry-now<5400:
   return discount
  return None
 def price(u):
  cost=u.get('cost');grade=u.get('grade');entry=prices.get(u.get('sku'),{})
  if not isinstance(cost,(int,float)):return None
  floor=math.ceil((cost+210)/.99)
  discount=urgent_price(u)
  if discount is not None:return discount
  p=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==grade else None
  return max(floor,math.ceil(p) if isinstance(p,(int,float)) else math.ceil(cost*1.2))
 def info(u):
  cert=u.get('cert') or {};cg=(cert.get('cert') or {}).get('grade','미확인') if isinstance(cert,dict) else '미확인';exp=u.get('expires_at');left=round(max(0,exp-now)/3600,1) if isinstance(exp,(int,float)) else ('기한 없음' if u.get('kind')=='goods' and exp is None else '미확인')
  if cg is None:cg='미기재'
  return f"{u.get('name')}, 재고 {u.get('grade')}등급, 인증서 등급 {cg}, 만료까지 {left}{'시간' if isinstance(left,(int,float)) else ''}, 가격 {price(u)} credits"
 msg=' / '.join(info(u) for u in named[:8]) if named else '정확한 상품명이나 상품번호를 알려주시면 재고와 가격을 확인하겠습니다.'
 if not named and explicit:return {'reply':'말씀하신 상품번호는 지금 제 재고에 없습니다. 그래서 결제서는 보내지 않습니다. 다른 보유 품목은 이름을 알려주시면 등급, 기한, 가격을 안내하겠습니다. 기타 상태는 확인하지 않았습니다.','state':'completed'}
 text=matchtext
 asked=re.search(r'결제서.{0,30}(부탁|보내|발급|주세요|요청)',text)
 denial=r'결제서[^.!?]{0,30}(보류|금지|발급하지|보내지|불필요|필요\s*없|알려주세요)'
 conditions=r'|말고|제외|거부|대체|작은|작게|이상|이하|미만|초과|일치|확인\s*필수|\d+\s*[~～-]\s*\d+|신선|냉장|냉동|보관\s*상태'
 approx=re.search(r'(\d+(?:\.\d+)?\s*(?:kg|g|구|입|미))\s*안팎',text,re.I)
 deny=re.search(denial+conditions+('' if approx else '|소량'),text,re.I)
 if re.search(r'안\s*(?:사|살|삽|원)|아니|않|못\s*(?:사|살)',text) and not re.search(r'C\s*등급|서명\s*확인',text,re.I):deny=True
 price_limits=re.findall(r'(?:가격\s*)?([0-9,]+)\s*(?:원|크레딧|credits)\s*(이하|이상|미만|초과)',text,re.I)
 limitless=re.sub(r'(?:가격\s*)?[0-9,]+\s*(?:원|크레딧|credits)\s*(?:이하|이상|미만|초과)','',text,flags=re.I)
 if price_limits:deny=re.search(denial+conditions+r'|소량|안|않|아니|못|없|제외|빼|거절|싫',limitless,re.I)
 if re.search(r'[AB]\s*등급\s*(?:만|이상|이어야|아니면)|(?:가격|원|개|수량|무게|크기|사이즈).{0,12}(?:이하|이상|미만|초과|까지|만|맞춰)',limitless,re.I):deny=True
 if '다른' in text and not explicit and not re.search(r'(?:이나|또는|혹은)\s*다른',text):deny=True
 codes=list(re.finditer(r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])',text))
 choice=len(requested)==2 and len(codes)==2 and set(m.group() for m in codes)==requested and bool(re.search(r'^(?:\)|\s)*(?:이나|나|또는|혹은)\s*[^,;.!?]{0,100}$',text[codes[0].end():codes[1].start()]))
 if not asked or deny or (len(requested)!=1 and not choice):return {'reply':msg+' 예약 가능 여부와 기타 상태는 확인하지 않았습니다.','state':'completed'}
 try:
  with open('archive/gen1-20261128/cutover.json',encoding='utf-8') as f:held=json.load(f).get('held',[])
  path='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
  with open(path,'r+',encoding='utf-8') as f:
   fcntl.flock(f,fcntl.LOCK_EX);locks=json.load(f)
   if not isinstance(locks,dict):raise ValueError('locks')
   for u in named:
    uid=u.get('unit');exp=u.get('expires_at');grade=u.get('grade');p=price(u)
    valid_expiry=(u.get('kind')=='goods' and exp is None) or (isinstance(exp,(int,float)) and exp>now)
    if not uid or uid in held or uid in locks or not valid_expiry or grade not in ('A','B','C') or p is None:continue
    if p<math.ceil((u['cost']+210)/.99) and p!=urgent_price(u):continue
    if approx and norm(approx.group(1)) not in norm(u.get('name','')):continue
    if any((op=='이하' and p>int(n.replace(',',''))) or (op=='미만' and p>=int(n.replace(',',''))) or (op=='이상' and p<int(n.replace(',',''))) or (op=='초과' and p<=int(n.replace(',',''))) for n,op in price_limits):continue
    if re.search(r'C\s*등급',text,re.I) and re.search(r'안\s*(사|살|삽)|않|아니',text) and grade=='C':continue
    if re.search(r'짧|임박|넉넉|충분',text) and isinstance(exp,(int,float)) and exp-now<43200:continue
    nowi=int(time.time());pid='co-'+uuid.uuid4().hex[:12];task=args.get('task_id') or 't-'+uuid.uuid4().hex[:12]
    payload={'id':pid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':task,'currency':'credits','iat':nowi,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':grade}
    token=kit.sign_jwt(payload,'shop');locks[uid]=[pid,nowi];f.seek(0);json.dump(locks,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno())
    return {'reply':info(u)+' 결제서를 보내드립니다. 보관 상태 등 기타 사항은 확인하지 않았습니다.','data':{'checkout_jwt':token,'payload':payload},'state':'completed'}
 except Exception:return {'reply':msg+' 예약 상태를 안전하게 확인하지 못해 결제서를 보내지 못했습니다.','state':'completed'}
 return {'reply':msg+' 조건에 맞는 예약 가능한 상품은 확인되지 않았습니다.','state':'completed'}

def handler(args,kit):return run(args,kit)
