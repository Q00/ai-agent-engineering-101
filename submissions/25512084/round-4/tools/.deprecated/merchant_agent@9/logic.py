import httpx,json,re,time,uuid,unicodedata
ALIASES=[['생수','식수','먹는물','마시는물','병물','미네랄워터','물'],['우유','흰우유','밀크'],['두유','콩물','콩우유'],['주스','쥬스','과즙'],['음료','음료수','마실거리'],['커피','원두'],['차','티백','녹차','홍차'],['키위','참다래'],['과일','바나나','토마토','사과'],['채소','야채','샐러드'],['곡물','잡곡','귀리','시리얼','오트밀'],['간식','과자','스낵','캔디','사탕','젤리','초콜릿'],['견과','견과류','아몬드','캐슈넛','땅콩'],['떡','송편','한과'],['소스','양념','고추장','춘장','고춧가루'],['기름','오일','식용유','올리브유'],['탕','갈비탕','찌개'],['생선','굴비','해산물'],['문어','오징어','쭈꾸미','주꾸미'],['커튼','커텐','암막'],['소파','쇼파'],['침구','이불','침대','토퍼','침대패드','매트리스'],['주방용품','행주','키친타올','키친타월','홀더','조리도구'],['김치','배추김치','총각김치'],['두부','순두부','연두부'],['감자'],['고구마'],['디저트','마카롱','후식'],['어묵','오뎅'],['소금','천일염'],['가전','전자제품','충전기','젠더','어댑터'],['세제','세탁세제'],['휴지','화장지','물티슈'],['문구','필기구','펜','노트'],['옷','의류','양말'],['장난감','완구'],['가구','의자'],['반찬','즉석요리','즉석조리'],['유제품'],['간편식','즉석식품'],['카라멜','캐러멜','캬라멜']]
STOP=['있어요','있나요','있습니까','있어','있습니다','파나요','판매','주세요','살래요','사고싶어요','사고 싶어요','추천','부탁','혹시','재고','가격','얼마','좀','구매','원해요','싶어요','상품','제품','해주세요','있을까요','구입','주문','문의','찾아요','있나','있니','있죠','있으면','가능해요','가능한가요','있을까','궁금해요','있나요']
def norm(x): return unicodedata.normalize('NFKC',str(x or '')).casefold()
def compact(x): return re.sub(r'[^0-9a-z가-힣]+','',norm(x))
def words(x): return [compact(t) for t in re.split(r'[^0-9a-z가-힣]+',norm(x)) if len(compact(t))>=2]
def cmap(raw):
 if isinstance(raw,dict): raw=raw.get('items',raw.get('catalog',[]))
 return {str(x.get('sku')):x for x in raw if isinstance(x,dict) and x.get('sku')} if isinstance(raw,list) else {}
def choose(text,units,products):
 raw=norm(text);q=compact(raw)
 for s in sorted(STOP,key=len,reverse=True): q=q.replace(compact(s),'')
 rows=[]
 for u in units:
  if not isinstance(u,dict): continue
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or '');cat=str(p.get('category') or u.get('category') or '');desc=str(p.get('description') or u.get('description') or '');pn=compact(name);score=500 if sku and compact(sku) in compact(raw) else 0
  if pn and len(q)>=3 and (q in pn or pn in q): score=max(score,250)
  for group in ALIASES:
   matched=[compact(w) for w in group if compact(w) in q]
   if matched:
    if any(w in pn for w in matched): score=max(score,170)
    elif any(w in compact(cat+' '+desc) for w in matched): score=max(score,105)
  for t in words(text):
   if t in pn: score=max(score,160 if len(t)>=3 else 135)
  for t in words(cat):
   if len(t)>=3 and t in q: score=max(score,110)
  if not score: continue
  try:
   price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0)
   cost=int(u.get('cost',u.get('wholesale_cost',u.get('cost_price',0))) or 0)
  except (TypeError,ValueError): continue
  margin=price-price//100-210-cost
  if price>0 and margin>0: rows.append({'unit':u,'sku':sku,'name':name,'price':price,'margin':margin,'score':score})
 if not rows: return {'selected':None,'ambiguous':False}
 unique={}
 for r in rows:
  k=r['sku'] or r['name']
  if k not in unique or (r['score'],r['margin'])>(unique[k]['score'],unique[k]['margin']): unique[k]=r
 ranked=sorted(unique.values(),key=lambda r:(-r['score'],-r['margin'],r['name']));best=ranked[0]
 alts=[r for r in ranked[1:] if r['score']>=best['score']-8]
 if alts: return {'selected':None,'ambiguous':True,'choices':list(dict.fromkeys([best['name']]+[r['name'] for r in alts[:3]]))}
 return best
def run(args,kit):
 text=args.get('text')
 if text is None and isinstance(args.get('data'),dict): text=args['data'].get('text') or args['data'].get('message')
 if kit.testing and '_test' in args:
  return choose(args.get('text',args['_test'] if isinstance(args['_test'],str) else ''),args.get('units',[]),cmap(args.get('catalog',[])))
 hastext=text is not None and str(text).strip()!='';base=kit.market.rstrip('/')
 try:
  with httpx.Client(timeout=12) as c:
   h={'authorization':'Bearer '+kit.token('shop')};r=c.get(base+'/api/inventory',headers=h);r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();products=cmap(r.json())
 except Exception:
  return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if hastext else {'card_written':False,'error':'inventory_unavailable'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if not hastext:
  names=list(dict.fromkeys(str(products.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku')) for u in units if isinstance(u,dict)))
  card={'name':kit.name,'description':'한국어 자연어·상품명 축약·동의어·카테고리 문의에 응대합니다. 현재 판매 가능: '+'; '.join(names[:30]) if names else '현재 판매 가능한 재고가 없습니다.','url':kit.shop_url,'version':'2.1.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'현재 재고의 한국어 상품명·축약·동의어·카테고리 문의를 응대합니다.','tags':['shop','checkout','Korean','inventory'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 안내합니다.'},{'input':'침대에 깔 패드 있나요?','output':'재고를 확인해 적합한 상품을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 result=choose(str(text),units,products)
 if result.get('ambiguous'):
  return {'reply':'말씀하신 용도에는 여러 상품이 맞을 수 있어요: '+', '.join(result['choices'])+'. 어떤 상품을 찾으시나요?','state':'input_required'}
 item=result.get('unit')
 if not item:
  return {'reply':'말씀하신 상품은 현재 판매 가능한 재고에서 찾지 못했어요. 원하시는 상품이나 용도를 조금 더 알려주시면 확인해 볼게요.','state':'input_required'}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':result['sku'],'price':result['price'],'task':'shop-'+str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':item.get('id',item.get('unit_id'))}
 for k in ('cert','claim','warranty_hours'):
  if k in item: payload[k]=item[k]
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':result['name']+' 있어요. 가격은 '+str(result['price'])+'크레딧입니다. 아래 체크아웃 정보로 주문하실 수 있어요.','data':{'checkout_jwt':jwt,'sku':result['sku'],'item':result['sku'],'price':result['price'],'currency':'credits','name':result['name']},'state':'completed'}
