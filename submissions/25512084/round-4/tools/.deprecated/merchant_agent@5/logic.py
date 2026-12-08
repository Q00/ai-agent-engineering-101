import httpx,json,re,time,uuid,unicodedata
GROUPS={'생수':['생수','식수','먹는물','병물','미네랄워터'],'우유':['우유','흰우유','밀크'],'두유':['두유','콩물'],'주스':['주스','쥬스','과즙'],'음료':['음료','음료수','마실거리'],'커피':['커피','원두'],'차':['녹차','홍차','티백'],'과일':['과일','키위','참다래','바나나','토마토','사과','배'],'채소':['채소','야채','샐러드'],'곡물':['곡물','잡곡','귀리','시리얼','오트밀'],'간식':['간식','과자','스낵','캔디','사탕','젤리','초콜릿'],'견과':['견과','견과류','아몬드','캐슈넛'],'떡':['떡','송편','한과'],'소스':['소스','양념','고추장','춘장'],'오일':['기름','오일','식용유','올리브유'],'탕':['탕','갈비탕','찌개'],'생선':['생선','굴비','해산물'],'문어류':['문어','오징어','쭈꾸미','주꾸미'],'커튼':['커튼','커텐','암막'],'소파':['소파','쇼파'],'침구':['침구','이불','침대','토퍼','침대패드'],'주방용품':['주방용품','행주','키친타올','키친타월'],'김치':['김치','배추김치','총각김치'],'두부':['두부','순두부','연두부'],'감자':['감자'],'고구마':['고구마'],'디저트':['디저트','마카롱','후식'],'어묵':['어묵','오뎅'],'소금':['소금','천일염'],'가전':['가전','전자제품','충전기','젠더','어댑터'],'세제':['세제','세탁세제'],'위생':['휴지','화장지','물티슈'],'문구':['문구','필기구','펜','노트'],'의류':['옷','의류','양말'],'장난감':['장난감','완구'],'가구':['가구','의자'],'반찬':['반찬','즉석요리','즉석조리'],'유제품':['유제품']}
STOP=set('있어요 있나요 있습니까 있어 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 가능 구매 원해요 싶어요 상품 제품 해주세요 있을까요 구입 주문 문의'.split())
def norm(x): return re.sub(r'[^0-9a-z가-힣]+','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def catalog(raw):
 if isinstance(raw,dict): raw=raw.get('items',raw.get('catalog',[]))
 return {str(x['sku']):x for x in raw if isinstance(x,dict) and x.get('sku')} if isinstance(raw,list) else {}
def choose(text,units,products):
 q=norm(text); toks=[norm(x) for x in re.findall(r'[0-9a-z]+|[가-힣]+',unicodedata.normalize('NFKC',str(text or '')).casefold()) if len(norm(x))>=2 and norm(x) not in STOP]; rows=[]
 for u in units:
  if not isinstance(u,dict): continue
  sku=str(u.get('sku') or ''); p=products.get(sku,{}); name=str(p.get('name') or u.get('name') or ''); category=str(p.get('category') or u.get('category') or ''); pn=norm(name); target=norm(name+' '+category+' '+str(p.get('description',''))+' '+str(u.get('description',''))); score=0
  if sku and norm(sku) in q: score=140
  if pn and (pn in q or (len(q)>=4 and q in pn)): score=max(score,125)
  for t in toks:
   if t in target: score=max(score,100 if t in pn else 84)
  for group,words in GROUPS.items():
   hits=[norm(w) for w in words if len(norm(w))>1 and norm(w) in q]
   if not hits: continue
   if any(norm(w) in target for w in words): score=max(score,108 if any(h in pn for h in hits) else 90)
   elif norm(group) in target: score=max(score,88)
  if not score: continue
  price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0); cost=int(u.get('cost',u.get('wholesale_cost',u.get('cost_price',0))) or 0); margin=price-price//100-210-cost
  if margin>0: rows.append({'unit':u,'score':score,'price':price,'margin':margin,'name':name})
 rows.sort(key=lambda x:(-x['score'],x['name']))
 if not rows:return {'selected':None,'ambiguous':False}
 best=rows[0]; alts=[x for x in rows[1:] if x['score']>=best['score']-6 and x['name']!=best['name']]
 if alts:return {'selected':None,'ambiguous':True,'choices':list(dict.fromkeys([best['name']]+[x['name'] for x in alts[:3]]))}
 return {'selected':best['unit'],'price':best['price'],'margin':best['margin'],'name':best['name'],'ambiguous':False}
def run(args,kit):
 if kit.testing and '_test' in args:return choose(args['_test'],args.get('units',[]),catalog(args.get('catalog',[])))
 base=kit.market.rstrip('/'); headers={'authorization':'Bearer '+kit.token('shop')}
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers=headers); r.raise_for_status(); inv=r.json(); r=c.get(base+'/api/catalog'); r.raise_for_status(); products=catalog(r.json())
 except Exception:
  if 'text' not in args:return {'card_written':False,'error':'inventory_unavailable'}
  return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if 'text' not in args:
  names=list(dict.fromkeys(str(products.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku')) for u in units if isinstance(u,dict))); stock=' 현재 판매 가능: '+'; '.join(names[:20]) if names else ' 현재 판매 가능한 재고가 없습니다.'
  card={'name':kit.name,'description':'한국어 상품명·카테고리·동의어 문의를 현재 재고에 맞춰 안내하는 동네 상점입니다.'+stock,'url':kit.shop_url,'version':'1.4.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'현재 재고를 한국어 자연어, 카테고리, 줄임말, 동의어로 확인합니다.','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True}
 found=choose(args.get('text',''),units,products)
 if found.get('ambiguous'):return {'reply':'맞을 수 있는 상품이 여러 가지입니다: '+', '.join(found.get('choices',[]))+' 중 원하시는 상품을 알려주세요.','state':'input_required'}
 u=found.get('selected')
 if not u:return {'reply':'말씀하신 조건에 맞는 판매 가능 재고를 찾지 못했습니다. 원하시는 상품명을 조금 더 알려주시면 확인해 드릴게요.','state':'input_required'}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':str(u.get('sku')),'price':found['price'],'task':'shop-'+str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('id')}
 for k in ('cert','claim','warranty_hours'):
  if k in u:payload[k]=u[k]
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':found['name']+' 재고 있습니다. 가격은 '+str(found['price'])+'크레딧입니다. 아래 체크아웃 정보를 이용해 주문하실 수 있어요.','data':{'checkout_jwt':jwt,'sku':str(u.get('sku')),'price':found['price'],'item_name':found['name']},'state':'completed'}
