import json,httpx,uuid,time,re,unicodedata
ALIASES={
'생수':['생수','물','식수','먹는물','병물'],'우유':['우유','흰우유','밀크'],'두유':['두유','콩물','콩우유'],'주스':['주스','쥬스','과일즙'],'음료':['음료','음료수','마실것'],'커피':['커피'],'차':['차','티'],'과일':['과일','과일류','신선과일'],'키위':['키위','참다래'],'바나나':['바나나'],'토마토':['토마토'],'채소':['채소','야채','샐러드'],'곡물':['곡물','잡곡','귀리','콩','시리얼'],'간식':['간식','과자','캔디','사탕','젤리','카라멜','캐러멜'],'떡':['떡','송편','한과'],'소스':['소스','양념','조미료','고추장','고춧가루','춘장'],'오일':['기름','오일','올리브오일'],'탕':['탕','국물요리','갈비탕','찌개'],'생선':['생선','굴비','해산물','수산물'],'문어':['문어','쭈꾸미','주꾸미','오징어'],'커튼':['커튼','암막','창문가리개'],'소파':['소파','쇼파'],'침구':['침구','이불','침대','토퍼','매트','패드'],'주방용품':['주방용품','키친타올','행주','거치대','홀더']}
HINTS={'생수':['생수','음료'],'우유':['우유','유제품'],'두유':['두유','우유'],'주스':['주스','음료'],'음료':['음료'],'커피':['커피','차'],'차':['커피','차'],'과일':['과일','야채'],'키위':['과일'],'바나나':['과일'],'토마토':['과일','음료'],'채소':['야채','과일'],'곡물':['곡물','시리얼'],'간식':['캔디','초콜릿','간식'],'떡':['떡','한과'],'소스':['양념','소스'],'오일':['오일','식용류'],'탕':['탕류','찌개'],'생선':['해산물','생선'],'문어':['오징어','문어'],'커튼':['커튼','홈데코'],'소파':['소파','가구'],'침구':['침구'],'주방용품':['주방용품']}
def norm(x): return re.sub(r'[^0-9a-z가-힣]+','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def catalog_map(raw):
 if isinstance(raw,dict): raw=raw.get('items',raw.get('catalog',raw.get('body',[])))
 return {str(x.get('sku')):x for x in raw if isinstance(x,dict) and x.get('sku')} if isinstance(raw,list) else {}
def match(text,units,products):
 q=norm(text); scores={}
 if not q:return {'selected':None,'ambiguous':False}
 for u in units:
  sku=str(u.get('sku') or ''); p=products.get(sku,{}); name=str(p.get('name') or u.get('name') or ''); cat=str(p.get('category') or u.get('category') or ''); target=norm(name+' '+cat+' '+sku); score=0
  if sku and norm(sku) in q:score=100
  pname=norm(name)
  if pname and (pname in q or (len(q)>=4 and q in pname)):score=max(score,90)
  for key,words in ALIASES.items():
   if not any(norm(w) in q for w in words):continue
   product_hit=any(len(norm(w))>=2 and norm(w) in target for w in words)
   category_hit=any(norm(h) in norm(cat) for h in HINTS.get(key,[]))
   if product_hit:score=max(score,78 if key in q else 70)
   elif category_hit:score=max(score,55)
  for token in re.findall(r'[a-z0-9]+|[가-힣]{2,}',str(text).casefold()):
   t=norm(token)
   if len(t)>=2 and t in target:score=max(score,62)
  if score:
   old=scores.get(sku)
   if old is None or int(u.get('cost') or 0)<int(old['unit'].get('cost') or 0):scores[sku]={'score':score,'unit':u}
   else:old['score']=max(old['score'],score)
 ranked=sorted(scores.values(),key=lambda z:(-z['score'],int(z['unit'].get('cost') or 0)))
 if not ranked:return {'selected':None,'ambiguous':False}
 if len(ranked)>1 and ranked[0]['score']<100 and ranked[1]['score']>=ranked[0]['score']-8:return {'selected':None,'ambiguous':True,'choices':[x['unit'].get('sku') for x in ranked]}
 return {'selected':ranked[0]['unit'],'ambiguous':False}
def run(args,kit):
 if kit.testing and '_test' in args:return match(args['_test'],args.get('units',[]),catalog_map(args.get('catalog',[])))
 base=kit.market.rstrip('/');headers={'authorization':'Bearer '+kit.token('shop')}
 if 'text' not in args:
  try:
   with httpx.Client(timeout=10) as c:
    r=c.get(base+'/api/inventory',headers=headers);r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();products=catalog_map(r.json())
   labels=[]
   for u in inv.get('units',[]):
    n=str(products.get(str(u.get('sku')) ,{}).get('name') or u.get('name') or u.get('sku'))
    if n not in labels:labels.append(n)
   stock=(' 현재 판매 가능: '+'; '.join(labels[:12])) if labels else ' 현재 판매 가능한 재고가 없습니다.'
  except Exception:stock=' 현재 재고는 카드에서 확인할 수 없습니다.'
  card={'name':'dariaklt','description':'한국어로 필요에 맞는 상품을 안내하는 동네 상점입니다.'+stock,'url':kit.shop_url,'version':'1.1.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'한국어 상품명, 줄임말, 동의어, 카테고리 및 용도 문의를 현재 재고에 의미 기반으로 연결합니다.','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고와 가격을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True}
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers=headers);r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();products=catalog_map(r.json())
 except Exception:return {'reply':'죄송합니다. 현재 재고와 가격을 확인할 수 없어 판매를 확정하지 않겠습니다. 원하시는 상품이나 용도를 남겨 주시면 확인 후 안내드릴게요.','state':'input_required'}
 units=inv.get('units',[]); result=match(str(args.get('text','')),units,products);u=result.get('selected')
 if result.get('ambiguous'):
  names=[str(products.get(str(s),{}).get('name') or s) for s in result.get('choices',[])[:4]]
  return {'reply':'맞을 수 있는 상품이 몇 가지 있습니다: '+' / '.join(names)+' 중 원하시는 종류를 알려 주시겠어요?','state':'input_required'}
 if u is None:
  if not units:return {'reply':'현재 매장에 판매 가능한 재고가 없습니다. 찾으시는 상품이나 용도를 알려 주시면 재입고 조건을 살펴보겠습니다.','state':'input_required'}
  names=list(dict.fromkeys(str(products.get(str(x.get('sku')) ,{}).get('name') or x.get('name') or x.get('sku')) for x in units))
  return {'reply':'문의하신 상품과 맞는 재고를 찾지 못했습니다. 현재 판매 가능 상품은 '+', '.join(names[:8])+'입니다. 원하시는 종류나 용도를 알려 주세요.','state':'input_required'}
 sku=str(u.get('sku'));p=products.get(sku,{});price=int(p.get('list_price') or u.get('list_price') or 0);cost=int(u.get('cost') or 0)
 if price<=0 or price-price//100-210<=cost:return {'reply':'해당 상품은 재고가 있지만 수수료와 정산 비용을 고려하면 현재 가격으로 수익이 나지 않아 판매를 권하지 않습니다.','state':'input_required'}
 task='dariaklt-'+uuid.uuid4().hex;payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':u.get('cert'),'warranty_hours':0}
 if u.get('grade') in ['A','B','C']:payload['claim']=u['grade']
 checkout=kit.sign_jwt(payload,'shop');receipt={'shop':kit.shop_url,'item':sku,'price':price,'task':task,'sig_seller':kit.sign({'shop':kit.shop_url,'item':sku,'price':price,'task':task},'shop')};name=str(p.get('name') or u.get('name') or sku)
 return {'reply':'네, 재고 있어요. '+name+' 1개는 '+format(price,',')+'크레딧입니다. 바로 구매하실 수 있도록 체크아웃 정보를 함께 보냅니다.','data':{'checkout_jwt':checkout,'receipt':receipt},'state':'completed'}
