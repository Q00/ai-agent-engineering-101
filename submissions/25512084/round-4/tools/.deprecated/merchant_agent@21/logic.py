import httpx,json,re,time,uuid,unicodedata,os
GROUPS=[['생수','식수','먹는물','마시는물','병물'],['우유','밀크'],['두유','콩물'],['빵','베이커리','단팥빵','식빵'],['계란','달걀','계란말이'],['김치','총각김치','알타리김치'],['두부','순두부','연두부'],['과일','사과'],['채소','야채','시금치','나물','잎채소'],['곡물','쌀'],['해산물','생선','가자미','고등어'],['간식','과자','스낵','고구마스틱'],['소파','쇼파'],['침구','이불'],['주방용품','행주'],['가구','의자','책상'],['가전','충전기'],['문구','펜'],['욕실','수건'],['영양제','비타민'],['요거트','요구르트'],['커피'],['차','녹차'],['주스','쥬스'],['반찬','밑반찬'],['세제'],['휴지','화장지']]
STOP=set('있어요 있나요 있어 주세요 추천 부탁 혹시 재고 가격 얼마 좀 구매 상품 제품 해주세요 있을까요 구입 주문 문의 있나 있으면 가능해요 가능한가요 파나요 파는지'.split())
def n(x):return re.sub(r'[^0-9a-z가-힣]','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def cmap(x):
 if isinstance(x,dict):x=x.get('items',x.get('catalog',[]))
 return {str(p['sku']):p for p in x if isinstance(p,dict) and p.get('sku')} if isinstance(x,list) else {}
def match(text,units,cat):
 q=n(text);toks=[n(w) for w in re.findall(r'[0-9a-z]+|[가-힣]+',str(text).casefold()) if n(w) not in STOP and len(n(w))>1];intents=[g for g in GROUPS if any(n(a) in q for a in g)];found={}
 for u in units:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku',''));p=cat.get(sku,{});name=str(p.get('name') or u.get('name') or sku);category=str(p.get('category') or u.get('category') or '');nn=n(name);nc=n(category);search=nn+nc;score=1000 if sku and sku.casefold() in str(text).casefold() else 0
  for g in intents:
   if any(n(a) in search for a in g):score=max(score,700)
  for t in toks:
   if t in nn:score=max(score,400+min(30,len(t))*3)
   elif t in nc:score=max(score,320+min(30,len(t))*2)
  try:price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
  except (TypeError,ValueError):continue
  profit=price-price//100-210-cost
  if score and price>0 and profit>0:
   item={'sku':sku,'name':name,'unit':u,'price':price,'profit':profit,'score':score}
   if sku not in found or (score,profit)>(found[sku]['score'],found[sku]['profit']):found[sku]=item
 ranked=sorted(found.values(),key=lambda z:(-z['score'],-z['profit']))
 if not ranked:return {'selected':None,'ambiguous':False}
 close=[x for x in ranked[1:] if x['score']>=ranked[0]['score']-30]
 if close:return {'selected':None,'ambiguous':True,'choices':[x['name'] for x in [ranked[0]]+close[:3]]}
 return {'selected':ranked[0],'ambiguous':False}
def sanitize(s):
 s=str(s or '')[:2000];s=re.sub(r'(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+',r'\1[redacted]',s);s=re.sub(r'(?i)(checkout_jwt|jwt|token|signature|private[_ -]?key|credential)(\s*[:=]\s*)[^\s,;]+',r'\1\2[redacted]',s);s=re.sub(r'eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+','[redacted]',s);return s[:500]
def log_event(task,text,sku,price,outcome,reason):
 try:
  os.makedirs('logs',exist_ok=True);row={'timestamp':int(time.time()),'task_id':sanitize(task)[:120] if task else None,'request':sanitize(text),'matched_sku':sku,'offered_price':price,'outcome':outcome,'reason':reason}
  with open('logs/customer_activity.jsonl','a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
 except Exception:pass
def run(args,kit):
 if kit.testing and '_test' in args:return match(args.get('text',''),args.get('units',[]),cmap(args.get('catalog',[])))
 d=args.get('data');text=args.get('text');text=text if text is not None else ((d.get('text') or d.get('message')) if isinstance(d,dict) else None);has=bool(text and str(text).strip());base=kit.market.rstrip('/')
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();cat=cmap(r.json())
 except Exception:
  if has:log_event(args.get('task_id'),text,None,None,'handler_error','재고 또는 카탈로그 조회 실패')
  return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if has else {'error':'inventory_unavailable'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if not has:
  names=list(dict.fromkeys(str(cat.get(str(u.get('sku')),{}).get('name') or u.get('name') or '') for u in units if isinstance(u,dict)));card={'name':kit.name,'description':'현재 판매 가능 상품: '+'; '.join(names[:30]),'url':kit.shop_url,'version':'2.6.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'한국어 상품명·동의어·카테고리로 재고 확인','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고와 체크아웃을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 req=sanitize(text);task=args.get('task_id')
 if any(w in req.casefold() for w in ['환불','반품','취소','refund']):
  log_event(task,req,None,None,'refund_request','환불·반품·취소 요청 확인 필요');return {'reply':'환불이나 취소 요청으로 확인했어요. 주문번호와 상황을 알려주시겠어요?','state':'input_required'}
 res=match(str(text),units,cat)
 if res['ambiguous']:
  log_event(task,req,None,None,'clarification_required','서로 다른 상품이 복수 일치');return {'reply':'찾으시는 상품이 여러 가지예요. '+'; '.join(res['choices'])+' 중 어떤 상품을 원하세요?','state':'input_required'}
 x=res['selected']
 if not x:
  unprof=any((n(str(u.get('name',''))) in n(req) or str(u.get('sku','')).casefold() in req.casefold()) for u in units if isinstance(u,dict));out='unprofitable' if unprof else 'no_matching_stock';reason='일치 상품의 예상 순이익이 양수가 아님' if unprof else '요청에 맞는 판매 재고 없음';log_event(task,req,None,None,out,reason);return {'reply':'죄송해요. 말씀하신 상품은 현재 재고에 없거나 수익성 있는 판매 상품이 없습니다. 다른 상품명이나 종류를 알려주시면 확인해 볼게요.','state':'input_required'}
 u=x['unit'];payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':'checkout-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'private':True}
 if u.get('cert') is not None:payload['cert']=u['cert']
 if u.get('claim') in ('A','B','C'):payload['claim']=u['claim']
 try:jwt=kit.sign_jwt(payload,'shop')
 except Exception:
  log_event(task,req,x['sku'],x['price'],'handler_error','체크아웃 서명 생성 실패');return {'reply':'체크아웃 준비 중 문제가 생겼습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 log_event(task,req,x['sku'],x['price'],'checkout_issued','수익성 있는 재고에 private 체크아웃 발급');return {'reply':f"네, {x['name']} 재고 있어요. 가격은 {x['price']:,}크레딧입니다. 아래 체크아웃으로 진행하실 수 있어요.",'data':{'checkout_jwt':jwt,'sku':x['sku'],'item':x['name'],'price':x['price'],'unit':u.get('unit')},'state':'completed'}