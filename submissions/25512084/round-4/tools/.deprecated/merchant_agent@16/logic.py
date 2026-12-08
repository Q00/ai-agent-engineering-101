import httpx,json,re,time,uuid,unicodedata
GROUPS=[['생수','식수','먹는물','마시는물','병물'],['우유','밀크'],['두유','콩물'],['주스','쥬스'],['커피'],['차','녹차','홍차'],['빵','베이커리','단팥빵'],['계란','달걀'],['김치','총각김치','알타리김치'],['두부','순두부'],['떡','송편'],['탕','국','찌개'],['과일','사과','키위'],['채소','야채','시금치','샐러드'],['곡물','쌀','귀리'],['해산물','생선','굴비','고등어'],['간식','과자','스낵'],['소스','양념','고추장'],['기름','오일','식용유'],['커튼','커텐','암막'],['소파','쇼파'],['침구','이불','토퍼','침대패드'],['주방용품','행주','키친타올'],['가구','의자','책상'],['가전','충전기'],['세제'],['휴지','화장지'],['문구','펜','노트'],['옷','양말'],['장난감','완구'],['어묵','오뎅'],['디저트','마카롱'],['욕실','수건'],['영양제','비타민'],['요거트','요구르트']]
STOP=set('있어요 있나요 있어 주세요 추천 부탁 혹시 재고 가격 얼마 좀 구매 상품 제품 해주세요 있을까요 구입 주문 문의 있나 있으면 가능해요 가능한가요'.split())
def n(x):return re.sub(r'[^0-9a-z가-힣]','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def cmap(x):
 if isinstance(x,dict):x=x.get('items',x.get('catalog',[]))
 return {str(p['sku']):p for p in x if isinstance(p,dict) and p.get('sku')} if isinstance(x,list) else {}
def match(text,units,cat):
 q=n(text);toks=[n(w) for w in re.findall(r'[0-9a-z]+|[가-힣]+',str(text).casefold()) if n(w) not in STOP and len(n(w))>1]; intents=[g for g in GROUPS if any(n(a) in q for a in g)]; found={}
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
def run(args,kit):
 if kit.testing and '_test' in args:return match(args.get('text',''),args.get('units',[]),cmap(args.get('catalog',[])))
 d=args.get('data');text=args.get('text');text=text if text is not None else ((d.get('text') or d.get('message')) if isinstance(d,dict) else None);has=bool(text and str(text).strip());base=kit.market.rstrip('/')
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();cat=cmap(r.json())
 except Exception:return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if has else {'error':'inventory_unavailable'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if not has:
  names=list(dict.fromkeys(str(cat.get(str(u.get('sku')),{}).get('name') or u.get('name') or '') for u in units if isinstance(u,dict)));card={'name':kit.name,'description':'현재 판매 가능 상품: '+'; '.join(names[:30]),'url':kit.shop_url,'version':'2.5.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'한국어 상품명·동의어·카테고리로 재고 확인','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고와 체크아웃을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 res=match(str(text),units,cat)
 if res['ambiguous']:return {'reply':'찾으시는 상품이 여러 가지예요. '+'; '.join(res['choices'])+' 중 어떤 상품을 원하세요?','state':'input_required'}
 x=res['selected']
 if not x:return {'reply':'죄송해요. 말씀하신 상품은 현재 재고에 없거나 수익성 있는 판매 상품이 없습니다. 다른 상품명이나 종류를 알려주시면 확인해 볼게요.','state':'input_required'}
 u=x['unit'];payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':'checkout-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
 if u.get('cert') is not None:payload['cert']=u['cert']
 if u.get('claim') in ('A','B','C'):payload['claim']=u['claim']
 try:jwt=kit.sign_jwt(payload,'shop')
 except Exception:return {'reply':'체크아웃 준비 중 문제가 생겼습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 return {'reply':f"네, {x['name']} 재고 있어요. 가격은 {x['price']:,}크레딧입니다. 아래 체크아웃으로 진행하실 수 있어요.",'data':{'checkout_jwt':jwt,'sku':x['sku'],'item':x['name'],'price':x['price'],'unit':u.get('unit')},'state':'completed'}