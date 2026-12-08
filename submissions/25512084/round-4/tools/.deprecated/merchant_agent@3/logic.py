import json,httpx,uuid,time,re,unicodedata
ALIASES={'생수':['생수','물','식수','먹는물','병물','생수병','미네랄워터'],'우유':['우유','흰우유','밀크','유제품'],'두유':['두유','콩물','콩우유'],'주스':['주스','쥬스','과일즙','과즙'],'음료':['음료','음료수','마실것','마실거리'],'커피':['커피','원두'],'차':['차','티','녹차','홍차'],'과일':['과일','신선과일'],'키위':['키위','참다래'],'바나나':['바나나'],'토마토':['토마토'],'채소':['채소','야채','샐러드'],'곡물':['곡물','잡곡','귀리','콩','시리얼','오트밀'],'간식':['간식','과자','스낵','캔디','사탕','젤리','카라멜','캐러멜'],'견과':['견과','견과류','넛츠','아몬드','캐슈넛'],'떡':['떡','송편','한과'],'소스':['소스','양념','조미료','고추장','고춧가루','춘장'],'오일':['기름','오일','올리브오일','식용유'],'탕':['탕','국물요리','갈비탕','찌개'],'생선':['생선','굴비','해산물','수산물'],'문어':['문어','쭈꾸미','주꾸미','오징어'],'커튼':['커튼','암막','창문가리개'],'소파':['소파','쇼파'],'침구':['침구','이불','침대','토퍼','매트','패드'],'주방용품':['주방용품','키친타올','행주','거치대','홀더'],'김치':['김치','총각김치','배추김치'],'두부':['두부','연두부','순두부'],'감자':['감자'],'고구마':['고구마'],'디저트':['디저트','마카롱','후식'],'어묵':['어묵','오뎅'],'소금':['소금','천일염'],'가전':['가전','전자제품','usb','충전']}
CAT={'생수':['생수','음료'],'우유':['우유','두유','유제품'],'두유':['우유','두유','유제품'],'주스':['주스','음료'],'음료':['음료'],'커피':['커피','차'],'차':['커피','차'],'과일':['과일','야채'],'키위':['과일'],'바나나':['과일'],'토마토':['과일'],'채소':['야채','과일'],'곡물':['곡물','시리얼'],'간식':['캔디','초콜릿','간식','과자'],'견과':['견과류','과일'],'떡':['떡','한과'],'소스':['양념','소스'],'오일':['오일','식용류'],'탕':['탕류','찌개'],'생선':['해산물','생선'],'문어':['오징어','문어'],'커튼':['커튼','홈데코'],'소파':['소파','가구'],'침구':['침구'],'주방용품':['주방용품'],'김치':['김치'],'두부':['두부','즉석조리'],'감자':['야채'],'고구마':['야채','과자'],'디저트':['디저트'],'어묵':['즉석조리'],'소금':['양념','조미료'],'가전':['가전']}
STOP=set('있어요 있나요 있습니까 있어 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 하나요 가능 찾아요 찾고있어요 구매 원해요 싶어요 상품 제품 해주세요 있을까요 있니 구입 주문 문의'.split())
def norm(x):return re.sub(r'[^0-9a-z가-힣]+','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def cmap(raw):
 if isinstance(raw,dict):raw=raw.get('items',raw.get('catalog',raw.get('body',[])))
 return {str(x['sku']):x for x in raw if isinstance(x,dict) and x.get('sku')} if isinstance(raw,list) else {}
def match(text,units,products):
 q=norm(text);tokens=[norm(x) for x in re.findall(r'[0-9a-z]+|[가-힣]+',unicodedata.normalize('NFKC',str(text)).casefold())];tokens=[t for t in tokens if len(t)>=2 and t not in STOP]; rows={}
 if not q:return {'selected':None,'ambiguous':False}
 for u in units:
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or '');cat=str(p.get('category') or u.get('category') or '');pn=norm(name);cn=norm(cat);target=pn+cn+norm(sku);score=0
  if sku and norm(sku) in q:score=120
  if pn and (pn in q or (len(q)>=4 and q in pn)):score=max(score,105)
  for t in tokens:
   if t in target:score=max(score,86 if t in pn else 74)
  for k,words in ALIASES.items():
   hits=[norm(w) for w in words if norm(w) in q]
   if not hits:continue
   if any(norm(w) in target for w in words):score=max(score,94 if any(w in pn for w in hits) else 82)
   elif any(norm(h) in cn for h in CAT.get(k,[])):score=max(score,70)
  for t in tokens:
   if t in cn:score=max(score,72)
  if not score:continue
  price=int(u.get('list_price',p.get('list_price',0)) or 0);cost=int(u.get('cost') or 0);margin=price-price//100-210-cost
  row={'unit':u,'score':score,'margin':margin,'name':name};old=rows.get(sku)
  if old is None or (margin,score)>(old['margin'],old['score']):rows[sku]=row
 ranked=sorted([x for x in rows.values() if x['margin']>0],key=lambda x:(-x['score'],-x['margin'],x['name']))
 if not ranked:return {'selected':None,'ambiguous':False,'unprofitable':bool(rows)}
 best=ranked[0];near=[x for x in ranked[1:] if x['score']>=best['score']-7 and x['name']!=best['name']]
 if near:return {'selected':None,'ambiguous':True,'choices':[best['unit'].get('sku')]+[x['unit'].get('sku') for x in near[:3]]}
 return {'selected':best['unit'],'ambiguous':False,'estimated_margin':best['margin']}
def run(args,kit):
 if kit.testing and '_test' in args:return match(args['_test'],args.get('units',[]),cmap(args.get('catalog',[])))
 base=kit.market.rstrip('/');headers={'authorization':'Bearer '+kit.token('shop')}
 if 'text' not in args:
  try:
   with httpx.Client(timeout=10) as c:
    r=c.get(base+'/api/inventory',headers=headers);r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();products=cmap(r.json())
   labels=list(dict.fromkeys(str(products.get(str(x.get('sku')),{}).get('name') or x.get('name') or x.get('sku')) for x in inv.get('units',[])))
   stock=(' 현재 판매 가능: '+'; '.join(labels[:20])) if labels else ' 현재 판매 가능한 재고가 없습니다.'
  except Exception:stock=' 현재 재고는 카드에서 확인할 수 없습니다.'
  card={'name':'dariaklt','description':'한국어 상품명·카테고리·동의어와 용도 문의를 살펴드리는 동네 상점입니다.'+stock,'url':kit.shop_url,'version':'1.2.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'현재 재고 전체를 한국어 자연어, 상품명, 카테고리, 줄임말, 동의어 및 용도에 맞춰 확인하고 수익성 있는 상품을 안내합니다.','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True}
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers=headers);r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();products=cmap(r.json())
 except Exception:return {'reply':'죄송합니다. 현재 재고와 가격을 확인할 수 없어 판매를 확정하지 않겠습니다. 원하시는 상품이나 용도를 남겨 주시면 확인 후 안내드릴게요.','state':'input_required'}
 units=inv.get('units',[]);res=match(str(args.get('text','')),units,products);u=res.get('selected')
 if res.get('ambiguous'):
  names=[str(products.get(str(s),{}).get('name') or s) for s in res.get('choices',[])[:4]]
  return {'reply':'맞을 수 있는 상품이 몇 가지 있습니다: '+' / '.join(names)+' 중 원하시는 종류를 알려 주시겠어요?','state':'input_required'}
 if u is None:
  if not units:return {'reply':'현재 매장에 판매 가능한 재고가 없습니다. 찾으시는 상품이나 용도를 알려 주시면 재입고 조건을 살펴보겠습니다.','state':'input_required'}
  if res.get('unprofitable'):return {'reply':'문의에 맞는 재고는 있지만 현재 판매 조건에서 손실이 예상되어 판매를 제안하지 않겠습니다.','state':'input_required'}
  names=list(dict.fromkeys(str(products.get(str(x.get('sku')),{}).get('name') or x.get('name') or x.get('sku')) for x in units))
  return {'reply':'문의와 맞는 재고를 찾지 못했습니다. 현재 판매 가능 상품은 '+', '.join(names[:8])+'입니다. 찾으시는 종류나 용도를 알려 주세요.','state':'input_required'}
 sku=str(u.get('sku'));price=int(u.get('list_price',products.get(sku,{}).get('list_price',0)) or 0);task='sale-'+uuid.uuid4().hex
 payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
 if u.get('cert') is not None:payload['cert']=u['cert']
 try:checkout=kit.sign_jwt(payload,'shop')
 except Exception:return {'reply':'상품은 확인했지만 체크아웃 생성에 실패했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 name=str(products.get(sku,{}).get('name') or u.get('name') or sku)
 return {'reply':f'{name} 재고가 있습니다. 가격은 {price:,}크레딧입니다. 아래 체크아웃 정보로 구매하실 수 있어요.','data':{'checkout_jwt':checkout,'sku':sku,'price':price,'unit':u.get('unit'),'task':task},'state':'completed'}
