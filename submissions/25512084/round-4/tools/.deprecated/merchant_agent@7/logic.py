import httpx,json,re,time,uuid,unicodedata
A={'생수':['생수','식수','먹는물','병물','미네랄워터','물'],'우유':['우유','흰우유','밀크'],'두유':['두유','콩물','콩우유'],'주스':['주스','쥬스','과즙'],'음료':['음료','음료수','마실거리'],'커피':['커피','원두'],'차':['녹차','홍차','티백'],'키위':['키위','참다래'],'과일':['과일','바나나','토마토','사과'],'채소':['채소','야채','샐러드'],'곡물':['곡물','잡곡','귀리','시리얼','오트밀'],'간식':['간식','과자','스낵','캔디','사탕','젤리','초콜릿'],'견과':['견과','견과류','아몬드','캐슈넛','땅콩'],'떡':['떡','송편','한과'],'소스':['소스','양념','고추장','춘장','고춧가루'],'오일':['기름','오일','식용유','올리브유'],'탕':['탕','갈비탕','찌개'],'생선':['생선','굴비','해산물'],'문어류':['문어','오징어','쭈꾸미','주꾸미'],'커튼':['커튼','커텐','암막'],'소파':['소파','쇼파'],'침구':['침구','이불','침대','토퍼','침대패드','매트리스'],'주방용품':['주방용품','행주','키친타올','키친타월'],'김치':['김치','배추김치','총각김치'],'두부':['두부','순두부','연두부'],'감자':['감자'],'고구마':['고구마'],'디저트':['디저트','마카롱','후식'],'어묵':['어묵','오뎅'],'소금':['소금','천일염'],'가전':['가전','전자제품','충전기','젠더','어댑터'],'세제':['세제','세탁세제'],'위생':['휴지','화장지','물티슈'],'문구':['문구','필기구','펜','노트'],'의류':['옷','의류','양말'],'장난감':['장난감','완구'],'가구':['가구','의자'],'반찬':['반찬','즉석요리','즉석조리'],'유제품':['유제품']}
STOP='있어요 있나요 있습니까 있어 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 구매 원해요 싶어요 상품 제품 해주세요 있을까요 구입 주문 문의 찾아요 있나 있니 있죠 있으면'.split()
def n(x):return re.sub(r'[^0-9a-z가-힣]+','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def cat(raw):
 if isinstance(raw,dict):raw=raw.get('items',raw.get('catalog',[]))
 return {str(x['sku']):x for x in raw if isinstance(x,dict) and x.get('sku')} if isinstance(raw,list) else {}
def toks(s):return list(dict.fromkeys(n(x) for x in re.split(r'[/|>,·()\[\]{}\s,:;]+',str(s or '')) if len(n(x))>=2))
def choose(text,units,products):
 raw=unicodedata.normalize('NFKC',str(text or '')).casefold();q=n(raw)
 for w in sorted(STOP,key=len,reverse=True):q=q.replace(n(w),'')
 rows=[]
 for u in units:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or '');category=str(p.get('category') or u.get('category') or '');pn=n(name);target=n(name+' '+category+' '+p.get('description','')+' '+u.get('description',''));score=0
  if sku and n(sku) in n(raw):score=200
  for t in toks(name):
   if t in q:score=max(score,140 if t in pn else 115)
   elif len(t)>=4 and q and q in t:score=max(score,108)
  if len(q)>=4 and q in pn:score=max(score,145)
  for t in toks(category):
   if t in q:score=max(score,105)
  for group,words in A.items():
   hits=[n(w) for w in words if n(w) in q]
   if hits and (any(n(w) in target for w in words) or n(group) in target):score=max(score,125 if any(h in pn for h in hits) else 103)
  if not score:continue
  price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0);cost=int(u.get('cost',u.get('wholesale_cost',u.get('cost_price',0))) or 0)
  if price and price-price//100-210-cost>0:rows.append({'unit':u,'sku':sku,'name':name,'price':price,'margin':price-price//100-210-cost,'score':score})
 if not rows:return {'selected':None,'ambiguous':False}
 uniq={}
 for r in rows:
  k=(r['sku'],n(r['name']))
  if k not in uniq or (r['score'],r['margin'])>(uniq[k]['score'],uniq[k]['margin']):uniq[k]=r
 rows=sorted(uniq.values(),key=lambda x:(-x['score'],-x['margin'],x['name']));best=rows[0];alts=[r for r in rows[1:] if r['score']>=best['score']-5]
 if alts:return {'selected':None,'ambiguous':True,'choices':list(dict.fromkeys([best['name']]+[r['name'] for r in alts[:3]]))}
 return best
def run(args,kit):
 if kit.testing and '_test' in args:return choose(args['_test'],args.get('units',[]),cat(args.get('catalog',[])))
 try:
  with httpx.Client(timeout=12) as c:
   h={'authorization':'Bearer '+kit.token('shop')};r=c.get(kit.market.rstrip('/')+'/api/inventory',headers=h);r.raise_for_status();inv=r.json();r=c.get(kit.market.rstrip('/')+'/api/catalog');r.raise_for_status();products=cat(r.json())
 except Exception:return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if 'text' in args else {'card_written':False,'error':'inventory_unavailable'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if 'text' not in args:
  names=list(dict.fromkeys(str(products.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku')) for u in units if isinstance(u,dict)))
  card={'name':kit.name,'description':'한국어 자연어와 상품 카테고리·동의어로 현재 재고를 안내합니다. 현재 판매 가능: '+'; '.join(names[:20]) if names else '현재 판매 가능한 재고가 없습니다.','url':kit.shop_url,'version':'1.6.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'재고 상품을 한국어 자연어로 찾아 유효한 체크아웃을 안내합니다.','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고와 가격, 체크아웃을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 found=choose(args.get('text',''),units,products)
 if found.get('ambiguous'):return {'reply':'맞는 상품이 여러 가지입니다: '+', '.join(found['choices'])+' 중 어떤 상품을 원하시나요?','state':'input_required'}
 u=found.get('unit')
 if not u:return {'reply':'요청하신 상품은 현재 판매 가능한 재고에서 찾지 못했습니다. 원하시는 상품이나 용도를 더 알려주시면 확인해 드릴게요.','data':{'demand':args.get('text','')},'state':'input_required'}
 unit=str(u.get('id') or u.get('unit') or u.get('unit_id') or '')
 if not unit:return {'reply':'죄송합니다. 해당 상품의 체크아웃 정보를 확인할 수 없습니다.','state':'input_required'}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':found['sku'],'price':found['price'],'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit}
 if u.get('cert') is not None:payload['cert']=u['cert']
 if u.get('claim') in ['A','B','C']:payload['claim']=u['claim']
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':found['name']+' 재고 있습니다. 가격은 '+str(found['price'])+'크레딧입니다. 체크아웃을 안내해 드립니다.','data':{'checkout_jwt':jwt,'item':found['sku'],'price':found['price'],'name':found['name']},'state':'completed'}
