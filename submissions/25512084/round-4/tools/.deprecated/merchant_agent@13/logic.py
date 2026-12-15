import httpx,json,re,time,uuid,unicodedata
GROUPS=[['생수','식수','먹는물','마시는물','병물','미네랄워터','물'],['우유','흰우유','밀크'],['두유','콩물'],['주스','쥬스','과즙'],['음료','음료수'],['커피','원두'],['차','티백','녹차','홍차'],['빵','베이커리','단팥빵','식빵','간식빵'],['계란','달걀'],['김치','총각김치','알타리김치','배추김치'],['반찬','밑반찬','즉석요리'],['두부','순두부','연두부'],['떡','송편','한과'],['탕','국','갈비탕','찌개'],['과일','키위','참다래','바나나','토마토','사과'],['채소','야채','샐러드','쌈채소','잎채소'],['곡물','잡곡','귀리','쌀','햅쌀','오트밀'],['견과','견과류','아몬드','캐슈넛','땅콩'],['해산물','생선','굴비','가자미','고등어','오징어','문어','쭈꾸미','주꾸미'],['간식','간식거리','주전부리','과자','스낵','캔디','사탕','젤리','초콜릿'],['소스','양념','고추장','춘장','고춧가루'],['기름','오일','식용유','올리브유'],['감자'],['고구마'],['커튼','커텐','암막'],['소파','쇼파'],['침구','이불','침대','토퍼','침대패드','매트리스','패드'],['주방용품','행주','키친타올','키친타월','홀더'],['가구','의자','테이블','책상'],['가전','전자제품','충전기','젠더','어댑터'],['세제','세탁세제'],['휴지','화장지','물티슈'],['문구','필기구','펜','노트'],['옷','의류','양말'],['장난감','완구'],['어묵','오뎅'],['소금','천일염'],['디저트','마카롱','후식'],['청소기','청소'],['욕실','샤워','수건'],['영양제','비타민'],['콩나물','숙주','시금치']]
STOP=set('있어요 있나요 있습니까 있어 있습니다 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 구매 원해요 싶어요 상품 제품 해주세요 있을까요 구입 주문 문의 찾아요 있나 있니 있죠 있으면 가능해요 가능한가요 있을까 궁금해요'.split())
def norm(x):return unicodedata.normalize('NFKC',str(x or '')).casefold()
def cp(x):return re.sub(r'[^0-9a-z가-힣]','',norm(x))
def cmap(x):
 if isinstance(x,dict):x=x.get('items',x.get('catalog',[]))
 return {str(p.get('sku')):p for p in x if isinstance(p,dict) and p.get('sku')} if isinstance(x,list) else {}
def match(text,units,products):
 raw=norm(text);q=cp(raw);ts=[cp(t) for t in re.findall(r'[0-9a-z]+|[가-힣]+',raw) if cp(t) not in STOP and len(cp(t))>1];rows=[]
 for u in units:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or sku);cat=str(p.get('category') or u.get('category') or '');leaf=cat.split('>')[-1];desc=str(p.get('description') or u.get('description') or '');pn,pc,pd=cp(name),cp(leaf),cp(desc);score=1000 if sku and sku in raw else 0
  if len(q)>1 and (q in pn or pn in q):score=max(score,500)
  for g in GROUPS:
   aliases=[cp(x) for x in g]
   if any(a in q for a in aliases):
    if any(a in pn for a in aliases):score=max(score,360)
    elif any(a in pc+pd for a in aliases):score=max(score,300)
  for t in ts:
   if t in pn:score=max(score,320 if len(t)>2 else 270)
   elif t in pc:score=max(score,250)
   elif t in pd:score=max(score,230)
  if not score:continue
  try:price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0);cost=int(u.get('cost',u.get('wholesale_cost',u.get('cost_price',0))) or 0)
  except (ValueError,TypeError):continue
  margin=price-price//100-210-cost
  if price>0 and margin>0:rows.append({'sku':sku,'name':name,'unit':u,'price':price,'margin':margin,'score':score})
 best={}
 for x in rows:
  k=x['sku'] or x['name']
  if k not in best or (x['score'],x['margin'])>(best[k]['score'],best[k]['margin']):best[k]=x
 ranked=sorted(best.values(),key=lambda x:(-x['score'],-x['margin'],x['name']))
 if not ranked:return {'selected':None,'ambiguous':False}
 close=[x for x in ranked[1:] if x['score']>=ranked[0]['score']-20]
 if close:return {'selected':None,'ambiguous':True,'choices':list(dict.fromkeys([ranked[0]['name']]+[x['name'] for x in close[:3]]))}
 return {'selected':ranked[0],'ambiguous':False}
def run(args,kit):
 if kit.testing and '_test' in args:return match(args.get('text',''),args.get('units',[]),cmap(args.get('catalog',[])))
 text=args.get('text');d=args.get('data')
 if text is None and isinstance(d,dict):text=d.get('text') or d.get('message')
 has=bool(text and str(text).strip());base=kit.market.rstrip('/');h={'authorization':'Bearer '+kit.token('shop')}
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers=h);r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();products=cmap(r.json())
 except Exception:return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if has else {'card_written':False,'error':'inventory_unavailable'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if not has:
  names=list(dict.fromkeys(str(products.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku')) for u in units if isinstance(u,dict)));cats=list(dict.fromkeys(str(products.get(str(u.get('sku')),{}).get('category') or u.get('category') or '') for u in units if isinstance(u,dict)))
  card={'name':kit.name,'description':(('현재 판매 가능 상품: '+'; '.join(names[:30])) if names else '현재 판매 가능한 재고가 없습니다.')+(' | 상품 분야: '+'; '.join(cats[:12]) if cats else ''),'url':kit.shop_url,'version':'2.4.1','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'한국어 상품명, 동의어, 하위 카테고리와 용도로 현재 재고를 안내합니다.','tags':['shop','checkout','Korean','inventory'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 안내합니다.'},{'input':'간식으로 빵 있나요?','output':'재고의 빵 상품을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 res=match(str(text),units,products)
 if res.get('ambiguous'):return {'reply':'찾으시는 상품이 여러 가지로 이해돼요. '+'; '.join(res['choices'])+' 중 어떤 상품을 원하세요?','state':'input_required'}
 x=res.get('selected')
 if not x:return {'reply':'말씀하신 상품은 현재 판매 가능한 재고가 없습니다. 찾으시는 종류나 용도를 알려주시면 확인해 볼게요.','state':'input_required'}
 u=x['unit'];unit=u.get('unit') or u.get('unit_id')
 if not unit:return {'reply':'죄송합니다. 체크아웃 정보를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':'checkout-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit}
 if u.get('cert') is not None:payload['cert']=u['cert']
 if u.get('grade') in ('A','B','C'):payload['claim']=u['grade']
 try:jwt=kit.sign_jwt(payload,'shop')
 except Exception:return {'reply':'죄송합니다. 체크아웃 발급에 실패해 다시 확인하겠습니다.','state':'input_required'}
 return {'reply':'네, '+x['name']+' 재고 있어요. 가격은 '+format(x['price'],',')+'크레딧입니다. 원하시면 이 체크아웃으로 주문해 주세요.','data':{'checkout_jwt':jwt,'sku':x['sku'],'price':x['price']},'state':'completed'}
