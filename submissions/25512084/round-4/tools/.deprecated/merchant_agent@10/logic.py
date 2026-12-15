import httpx,json,re,time,uuid,unicodedata
GROUPS=[['생수','식수','먹는물','마시는물','병물','미네랄워터','물'],['우유','흰우유','밀크'],['두유','콩물','콩우유'],['주스','쥬스','과즙'],['음료','음료수','마실거리'],['커피','원두'],['차','티백','녹차','홍차'],['키위','참다래'],['과일','바나나','토마토','사과'],['채소','야채','샐러드'],['곡물','잡곡','귀리','시리얼','오트밀'],['간식','과자','스낵','캔디','사탕','젤리','초콜릿'],['견과','견과류','아몬드','캐슈넛','땅콩'],['떡','송편','한과'],['소스','양념','고추장','춘장','고춧가루'],['기름','오일','식용유','올리브유'],['탕','갈비탕','찌개'],['생선','굴비','해산물'],['문어','오징어','쭈꾸미','주꾸미'],['커튼','커텐','암막'],['소파','쇼파'],['침구','이불','침대','토퍼','침대패드','매트리스','패드'],['주방용품','행주','키친타올','키친타월','홀더','조리도구'],['김치','배추김치','총각김치'],['두부','순두부','연두부'],['감자'],['고구마'],['디저트','마카롱','후식'],['어묵','오뎅'],['소금','천일염'],['가전','전자제품','충전기','젠더','어댑터'],['세제','세탁세제'],['휴지','화장지','물티슈'],['문구','필기구','펜','노트'],['옷','의류','양말'],['장난감','완구'],['가구','의자'],['반찬','즉석요리','즉석조리'],['유제품'],['간편식','즉석식품'],['카라멜','캐러멜','캬라멜']]
STOP='있어요 있나요 있습니까 있어 있습니다 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 구매 원해요 싶어요 상품 제품 해주세요 있을까요 구입 주문 문의 찾아요 있나 있니 있죠 있으면 가능해요 가능한가요 있을까 궁금해요'.split()
def norm(x):return unicodedata.normalize('NFKC',str(x or '')).casefold()
def comp(x):return re.sub(r'[^0-9a-z가-힣]','',norm(x))
def cmap(x):
 if isinstance(x,dict):x=x.get('items',x.get('catalog',[]))
 return {str(p['sku']):p for p in x if isinstance(p,dict) and p.get('sku')} if isinstance(x,list) else {}
def choose(text,units,products):
 raw=norm(text);q=comp(raw)
 for s in sorted(STOP,key=len,reverse=True):q=q.replace(comp(s),'')
 qterms=set(re.findall(r'[0-9a-z]+|[가-힣]{1,}',q));rows=[]
 for u in units:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or sku);cat=str(p.get('category') or u.get('category') or '');desc=str(p.get('description') or u.get('description') or '');pn=comp(name);pc=comp(cat);pd=comp(desc);score=500 if sku and comp(sku) in comp(raw) else 0
  if pn and len(q)>=2 and (q in pn or pn in q):score=max(score,260)
  for group in GROUPS:
   aliases=[comp(a) for a in group];queryhits=[a for a in aliases if a in q]
   if queryhits and any(a in pn for a in aliases):score=max(score,180)
   elif queryhits and any(a in pc or a in pd for a in aliases):score=max(score,115)
  for t in re.findall(r'[0-9a-z]+|[가-힣]{2,}',raw):
   t=comp(t)
   if t and t in pn:score=max(score,165)
  for t in re.findall(r'[가-힣]{2,}',cat):
   if comp(t) in q:score=max(score,110)
  if not score:continue
  try:price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0);cost=int(u.get('cost',u.get('wholesale_cost',u.get('cost_price',0))) or 0)
  except (TypeError,ValueError):continue
  margin=price-price//100-210-cost
  if price>0 and margin>0:rows.append({'score':score,'margin':margin,'name':name,'sku':sku,'unit':u,'price':price})
 if not rows:return {'selected':None,'ambiguous':False}
 unique={}
 for r in rows:
  key=r['sku'] or r['name']
  if key not in unique or (r['score'],r['margin'])>(unique[key]['score'],unique[key]['margin']):unique[key]=r
 ranked=sorted(unique.values(),key=lambda r:(-r['score'],-r['margin'],r['name']));best=ranked[0];alts=[r['name'] for r in ranked[1:] if r['score']>=best['score']-8 and r['sku']!=best['sku']]
 if alts:return {'selected':None,'ambiguous':True,'choices':list(dict.fromkeys([best['name']]+alts[:3]))}
 return {'selected':best,'ambiguous':False}
def run(args,kit):
 text=args.get('text')
 if text is None and isinstance(args.get('data'),dict):text=args['data'].get('text') or args['data'].get('message')
 if kit.testing and '_test' in args:return choose(args.get('text','' if args['_test'] is True else str(args['_test'])),args.get('units',[]),cmap(args.get('catalog',[])))
 has=bool(text and str(text).strip());base=kit.market.rstrip('/');h={'authorization':'Bearer '+kit.token('shop')}
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers=h);r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();products=cmap(r.json())
 except Exception:return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if has else {'card_written':False,'error':'inventory_unavailable'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if not has:
  names=list(dict.fromkeys(str(products.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku')) for u in units if isinstance(u,dict)))
  card={'name':kit.name,'description':('현재 판매 가능 상품: '+'; '.join(names[:30])) if names else '현재 판매 가능한 재고가 없습니다. 한국어 자연어, 동의어 및 카테고리 문의에 응대합니다.','url':kit.shop_url,'version':'2.2.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'현재 재고의 상품명·용도·한국어 동의어와 카테고리 문의에 응대합니다.','tags':['shop','checkout','Korean','inventory'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 바로 안내합니다.'},{'input':'침대에 깔 패드 있나요?','output':'재고에서 용도에 맞는 상품을 찾아 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 res=choose(str(text),units,products)
 if res.get('ambiguous'):return {'reply':'말씀하신 용도에 맞는 상품이 여러 가지예요: '+', '.join(res['choices'])+' 중 어떤 것을 찾으세요?','state':'input_required'}
 s=res.get('selected')
 if not s:return {'reply':'요청하신 상품은 현재 판매 가능한 재고에서 찾지 못했습니다. 찾으시는 상품이나 용도를 알려주시면 재고를 확인하겠습니다.','state':'input_required'}
 u=s['unit'];unitid=u.get('unit') or u.get('unit_id') or u.get('id')
 if not unitid:return {'reply':'죄송합니다. 해당 상품의 체크아웃 정보를 준비할 수 없습니다.','state':'input_required'}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':s['sku'],'price':s['price'],'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unitid}
 for k in ('cert','claim','warranty_hours','private'):
  if k in u:payload[k]=u[k]
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':s['name']+' 재고가 있습니다. 가격은 '+str(s['price'])+' 크레딧입니다. 아래 체크아웃 정보로 구매하실 수 있어요.','data':{'checkout_jwt':jwt,'sku':s['sku'],'item':s['sku'],'price':s['price'],'shop':kit.name,'shop_url':kit.shop_url},'state':'completed'}
