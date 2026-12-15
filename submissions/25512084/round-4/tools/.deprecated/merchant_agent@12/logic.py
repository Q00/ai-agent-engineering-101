import httpx,json,re,time,uuid,unicodedata
ALIASES=[['생수','생수팩','식수','먹는물','마시는물','병물','미네랄워터','물'],['우유','흰우유','밀크'],['두유','콩물','식물성우유'],['주스','쥬스','과즙'],['음료','음료수'],['커피','원두'],['차','티백','녹차','홍차'],['키위','참다래'],['과일','바나나','토마토','사과'],['채소','야채','샐러드'],['곡물','잡곡','귀리','시리얼','오트밀'],['간식','과자','스낵','캔디','사탕','젤리','초콜릿'],['견과','견과류','아몬드','캐슈넛','땅콩'],['떡','송편','한과'],['소스','양념','고추장','춘장','고춧가루'],['기름','오일','식용유','올리브유'],['탕','갈비탕','찌개'],['생선','굴비','해산물'],['문어','오징어','쭈꾸미','주꾸미'],['커튼','커텐','암막'],['소파','쇼파'],['침구','이불','침대','토퍼','침대패드','매트리스','패드'],['주방용품','행주','키친타올','키친타월','홀더','조리도구'],['김치','배추김치','총각김치'],['두부','순두부','연두부'],['감자'],['고구마'],['디저트','마카롱','후식'],['어묵','오뎅'],['소금','천일염'],['가전','전자제품','충전기','젠더','어댑터'],['세제','세탁세제'],['휴지','화장지','물티슈'],['문구','필기구','펜','노트'],['옷','의류','양말'],['장난감','완구'],['가구','의자'],['반찬','즉석요리'],['유제품'],['간편식','즉석식품'],['카라멜','캐러멜','캬라멜'],['계란','달걀'],['시금치','잎채소'],['콩나물','숙주'],['고등어','가자미'],['올리브오일']]
STOP='있어요 있나요 있습니까 있어 있습니다 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 구매 원해요 싶어요 상품 제품 해주세요 있을까요 구입 주문 문의 찾아요 있나 있니 있죠 있으면 가능해요 가능한가요 있을까 궁금해요'.split()
def norm(x):return unicodedata.normalize('NFKC',str(x or '')).casefold()
def compact(x):return re.sub(r'[^0-9a-z가-힣]','',norm(x))
def catalog_map(x):
 if isinstance(x,dict):x=x.get('items',x.get('catalog',[]))
 return {str(p.get('sku')):p for p in x if isinstance(p,dict) and p.get('sku')} if isinstance(x,list) else {}
def pick(text,units,products):
 raw=norm(text);q=compact(raw)
 for w in sorted(STOP,key=len,reverse=True):q=q.replace(compact(w),'')
 q=re.sub(r'^(은|는|이|가|을|를|도|에|로|으로|랑|하고)+','',q)
 rows=[]
 for u in units:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or sku);cat=str(p.get('category') or u.get('category') or '');desc=str(p.get('description') or u.get('description') or '');pn,pc,pd=compact(name),compact(cat),compact(desc);score=1000 if sku and compact(sku) in compact(raw) else 0
  if pn and len(q)>=2 and (q in pn or pn in q):score=max(score,500)
  for group in ALIASES:
   aa=[compact(a) for a in group]
   if any(a and a in q for a in aa):
    if any(a and a in pn for a in aa):score=max(score,320)
    elif any(a and a in pc+pd for a in aa):score=max(score,235)
  for part in re.split(r'[>/,;|()\[\] ]+',norm(cat)):
   t=compact(part)
   if len(t)>=2 and t in q:score=max(score,245 if len(t)>=3 else 210)
  for token in re.findall(r'[0-9a-z]+|[가-힣]{2,}',raw):
   t=compact(token)
   if len(t)>=2 and t in pn:score=max(score,300 if len(t)>=3 else 260)
   elif len(t)>=2 and t in pc:score=max(score,220)
  if not score:continue
  try:
   price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0)
   cost=int(u.get('cost',u.get('wholesale_cost',u.get('cost_price',0))) or 0)
  except (TypeError,ValueError):continue
  margin=price-price//100-210-cost
  if price>0 and margin>0:rows.append({'sku':sku,'name':name,'unit':u,'price':price,'margin':margin,'score':score})
 unique={}
 for row in rows:
  key=row['sku'] or row['name']
  if key not in unique or (row['score'],row['margin'])>(unique[key]['score'],unique[key]['margin']):unique[key]=row
 ranked=sorted(unique.values(),key=lambda z:(-z['score'],-z['margin'],z['name']))
 if not ranked:return {'selected':None,'ambiguous':False}
 alternatives=[z['name'] for z in ranked[1:] if z['score']>=ranked[0]['score']-12]
 if alternatives:return {'selected':None,'ambiguous':True,'choices':list(dict.fromkeys([ranked[0]['name']]+alternatives[:3]))}
 return {'selected':ranked[0],'ambiguous':False}
def run(args,kit):
 text=args.get('text');data=args.get('data')
 if text is None and isinstance(data,dict):text=data.get('text') or data.get('message')
 if kit.testing and '_test' in args:return pick(args.get('text',''),args.get('units',[]),catalog_map(args.get('catalog',[])))
 has=bool(text and str(text).strip());base=kit.market.rstrip('/');headers={'authorization':'Bearer '+kit.token('shop')}
 try:
  with httpx.Client(timeout=12) as client:
   r=client.get(base+'/api/inventory',headers=headers);r.raise_for_status();inventory=r.json()
   r=client.get(base+'/api/catalog');r.raise_for_status();products=catalog_map(r.json())
 except Exception:
  return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if has else {'card_written':False,'error':'inventory_unavailable'}
 units=inventory.get('units',[]) if isinstance(inventory,dict) else []
 if not has:
  names=list(dict.fromkeys(str(products.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku')) for u in units if isinstance(u,dict)))
  card={'name':kit.name,'description':('현재 판매 가능 상품: '+'; '.join(names[:30])) if names else '현재 판매 가능한 재고가 없습니다.','url':kit.shop_url,'version':'2.3.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'현재 재고의 상품명, 한국어 동의어, 카테고리 및 용도 문의를 매칭합니다.','tags':['shop','checkout','Korean','inventory'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 안내합니다.'},{'input':'침대에 깔 패드 있나요?','output':'용도에 맞는 재고 상품을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 result=pick(str(text),units,products)
 if result['ambiguous']:return {'reply':'요청에 맞는 상품이 여러 가지예요: '+', '.join(result['choices'])+' 중 어떤 것을 찾으세요?','state':'input_required'}
 item=result.get('selected')
 if not item:return {'reply':'말씀하신 상품은 현재 판매 가능한 재고가 없습니다. 찾으시는 종류나 용도를 알려주시면 입고 가능성을 확인해 볼게요.','state':'input_required'}
 unit=item['unit'];payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':item['sku'],'price':item['price'],'task':'sale-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('unit') or unit.get('id')}
 if unit.get('cert') is not None:payload['cert']=unit['cert']
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':f"네, {item['name']} 재고가 있어요. 가격은 {item['price']:,}크레딧입니다. 아래 체크아웃으로 구매하실 수 있습니다.",'data':{'checkout_jwt':jwt,'sku':item['sku'],'name':item['name'],'price':item['price']},'state':'completed'}
