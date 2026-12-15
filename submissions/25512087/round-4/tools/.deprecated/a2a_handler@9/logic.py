import httpx,time,math,uuid,re,json,fcntl

def run(args,kit):
 text=(args.get('text') or '').strip(); data=args.get('data') or {}; data=data if isinstance(data,dict) else {}; order=data.get('order') if isinstance(data.get('order'),dict) else data
 headers={'authorization':'Bearer '+kit.token('shop')}; key=str(args.get('context_id') or args.get('task_id') or '')
 def inventory():
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=headers,timeout=8); r.raise_for_status(); return r.json().get('units',[])
 def load():
  try:
   with open('offers.json',encoding='utf8') as f: return json.load(f)
  except Exception: return {}
 def save(o):
  with open('offers.json','w',encoding='utf8') as f: json.dump(o,f,ensure_ascii=False)
 try: units=inventory()
 except Exception: return {'reply':'재고 확인이 지연됩니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
 now=time.time()
 groups=[['계란','달걀'],['쌀','백미','현미'],['두부','순두부','연두부'],['김치'],['생수','먹는물'],['휴지','화장지','티슈','두루마리'],['라면','국수','면','파스타','누들'],['과자','간식','스낵'],['커피','원두'],['귀리','곡물','잡곡'],['우유','두유'],['세제','주방세제'],['키친타올','키친타월']]
 def norm(s): return re.sub(r'[^가-힣a-z0-9]','',str(s).lower())
 def score(u,query,acceptable=[]):
  q=norm(query); name=norm(u.get('name','')); cat=norm(u.get('category','')); sku=str(u.get('sku','')); s=0
  if sku in acceptable or (sku and sku.lower() in query.lower()): s=100
  if name and name in q: s=max(s,90)
  for g in groups:
   if any(norm(w) in q for w in g):
    if any(norm(w) in name for w in g): s=max(s,60)
    elif any(norm(w) in cat for w in g): s=max(s,35)
  for w in re.findall(r'[가-힣a-zA-Z0-9]{2,}',query):
   if norm(w) in name: s=max(s,45+min(len(w),10))
   elif norm(w) in cat: s=max(s,30)
  return s
 def price(u): return math.ceil((int(u['cost'])*1.15+210)/0.99)
 with open('offers.lock','a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX); offers=load(); offer=offers.get(key) if key else None
  simple=bool(re.fullmatch(r'(네|예|응|좋아요|좋습니다|살게요|구매할게요|구매합니다|주문할게요|결제할게요|주세요|진행해\s*주세요)[.!\s]*',text))
  explicit=bool(re.search(r'(구매|주문|결제)(할게요|합니다|해\s*주세요|하겠습니다)',text))
  offered=next((x for x in units if offer and x.get('unit')==offer.get('unit')),None)
  quantities=re.findall(r'(\d+)\s*(?:개|개입|개씩|봉|팩|병|세트|박스)',text)
  complex_agree=bool(explicit and offered and score(offered,text)>=35 and all(int(n)==1 for n in quantities) and not re.search(r'(말고|아니|취소|다른|또는|혹은|하고|이랑|와\s*함께|과\s*함께)',text))
  agree=simple or complex_agree
  if agree:
   if not offer or now-offer.get('time',0)>1800: return {'reply':'확인할 최근 견적이 없습니다. 원하시는 상품을 먼저 말씀해 주세요.','state':'input_required'}
   try: fresh=inventory()
   except Exception: return {'reply':'결제 전 재고 확인이 지연됩니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
   u=next((x for x in fresh if x.get('unit')==offer['unit'] and (not x.get('expires_at') or x['expires_at']>time.time())),None)
   if not u: return {'reply':'안내드린 상품이 품절 또는 기한 경과했습니다. 다시 찾아드릴까요?','state':'input_required'}
   p=offer['price']
   if p<price(u): return {'reply':'가격이 변경돼 새 견적을 확인해 주세요.','state':'input_required'}
  else:
   query=' '.join(str(x) for x in [text,order.get('sku',''),order.get('item',''),order.get('name',''),order.get('category','')]); acceptable=order.get('acceptable') if isinstance(order.get('acceptable'),list) else []
   try: minimum=max(0,float(order.get('use_within_hours') or 0))*3600
   except (TypeError,ValueError): minimum=0
   budget=order.get('budget'); candidates=[u for u in units if score(u,query,acceptable)>0 and (not u.get('expires_at') or u['expires_at']>now+minimum) and (not isinstance(budget,(int,float)) or price(u)<=budget)]
   if not candidates: return {'reply':'조건에 맞는 재고가 없습니다. 다른 상품명을 말씀해 주세요.','state':'input_required'}
   candidates.sort(key=lambda u:(-score(u,query,acceptable),price(u),u.get('expires_at') or float('inf'))); u=candidates[0]; p=price(u)
   if key:
    offers={k:v for k,v in offers.items() if now-v.get('time',0)<1800}; offers[key]={'unit':u['unit'],'price':p,'time':now}; save(offers)
  exp=u.get('expires_at'); life='기한 없음' if not exp else '약 %.1f시간 남음'%((exp-now)/3600); lp=u.get('list_price') or 0
  comp=('정가 대비 %.1f%% 할인'%((1-p/lp)*100) if lp and p<=lp else '정가 대비 %.1f%% 높음'%((p/lp-1)*100) if lp else '정가 정보 없음')
  cert=u.get('cert') or {}; certgrade=(cert.get('cert') or {}).get('grade'); cg=certgrade if certgrade else '등급 미기재'
  message=f"{u['name']} 1개 {p:,}크레딧, {comp}. 인증서 {cg}, 현재 {u['grade']}등급, 유통기한 {life}. 보증 24시간(문제 확인 후 환불)."
  if not agree: return {'reply':message+' 1개 구매에 동의하시면 결제서를 드립니다.','state':'input_required'}
  payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':args.get('task_id') or str(uuid.uuid4()),'currency':'credits','iat':int(now),'unit':u['unit'],'cert':cert,'claim':u['grade'],'warranty_hours':24}
  jwt=kit.sign_jwt(payload,'shop'); offers.pop(key,None); save(offers)
  return {'reply':message+' 재고 확인한 서명 결제서입니다.','data':{'checkout_jwt':jwt,'certificate':cert,'grade':u['grade'],'expires_at':exp,'warranty_hours':24,'price':p,'sku':u['sku']},'state':'completed'}
