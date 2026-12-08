import json,httpx,uuid,time,re,unicodedata
A={'생수':['물','생수','식수','먹는물','병물','생수병','미네랄워터'],'우유':['우유','흰우유','밀크'],'두유':['두유','콩물'],'주스':['주스','쥬스','과즙'],'음료':['음료','음료수','마실거리'],'커피':['커피','원두'],'차':['차','녹차','홍차'],'과일':['과일','키위','참다래','바나나','토마토'],'채소':['채소','야채','샐러드'],'곡물':['곡물','잡곡','귀리','시리얼','오트밀'],'간식':['간식','과자','스낵','캔디','사탕','젤리','초콜릿'],'견과':['견과','견과류','아몬드'],'떡':['떡','송편','한과'],'소스':['소스','양념','고추장'],'오일':['기름','오일','식용유'],'탕':['탕','갈비탕','찌개'],'생선':['생선','굴비','해산물'],'문어':['문어','오징어','주꾸미'],'커튼':['커튼','암막'],'소파':['소파','쇼파'],'침구':['침구','이불','침대','토퍼'],'주방용품':['주방용품','행주','키친타올'],'김치':['김치','배추김치'],'두부':['두부','순두부'],'감자':['감자'],'고구마':['고구마'],'디저트':['디저트','마카롱','후식'],'어묵':['어묵','오뎅'],'소금':['소금','천일염'],'가전':['가전','전자제품','충전'],'세제':['세제','세탁세제'],'위생':['휴지','화장지','물티슈'],'문구':['문구','필기구','펜','노트'],'의류':['옷','의류','양말'],'장난감':['장난감','완구']}
C={'생수':['생수','음료'],'우유':['우유','유제품'],'두유':['두유','유제품'],'주스':['주스','음료'],'음료':['음료'],'커피':['커피'],'차':['차'],'과일':['과일'],'채소':['채소','야채'],'곡물':['곡물'],'간식':['간식','과자','캔디'],'견과':['견과류'],'떡':['떡'],'소스':['소스','양념'],'오일':['오일'],'탕':['탕류'],'생선':['생선','해산물'],'문어':['문어'],'커튼':['커튼'],'소파':['가구','소파'],'침구':['침구'],'주방용품':['주방용품'],'김치':['김치'],'두부':['두부'],'감자':['야채'],'고구마':['야채'],'디저트':['디저트'],'어묵':['즉석조리'],'소금':['조미료','양념'],'가전':['가전'],'세제':['생활용품'],'위생':['위생용품'],'문구':['문구'],'의류':['의류'],'장난감':['완구']}
STOP=set('있어요 있나요 있습니까 있어 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 가능 구매 원해요 싶어요 상품 제품 해주세요 있을까요 구입 주문 문의'.split())
def n(x):return re.sub(r'[^0-9a-z가-힣]+','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def catalog(raw):
 if isinstance(raw,dict):raw=raw.get('items',raw.get('catalog',[]))
 return {str(x['sku']):x for x in raw if isinstance(x,dict) and x.get('sku')} if isinstance(raw,list) else {}
def match(text,units,products):
 q=n(text);tokens=[n(x) for x in re.findall(r'[0-9a-z]+|[가-힣]+',unicodedata.normalize('NFKC',str(text or '')).casefold()) if len(n(x))>=2 and n(x) not in STOP];rows=[]
 for u in units:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or '');cat=str(p.get('category') or u.get('category') or '');pn=n(name);cn=n(cat);target=n(name+' '+cat+' '+str(p.get('description',''))+' '+str(u.get('description','')));score=0
  if sku and n(sku) in q:score=130
  if pn and (pn in q or (len(q)>=4 and q in pn)):score=max(score,115)
  for t in tokens:
   if t in target:score=max(score,94 if t in pn else 82)
  for group,words in A.items():
   hits=[n(w) for w in words if n(w) in q]
   if hits:
    if any(n(w) in target for w in words):score=max(score,102 if any(h in pn for h in hits) else 89)
    elif any(n(h) in cn for h in C.get(group,[])):score=max(score,79)
  for t in tokens:
   if t in cn:score=max(score,80)
  if not score:continue
  price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0);margin=price-price//100-210-cost
  rows.append({'unit':u,'score':score,'price':price,'margin':margin,'name':name})
 rows=sorted((x for x in rows if x['margin']>0),key=lambda x:(-x['score'],-x['margin'],x['name']))
 if not rows:return {'selected':None,'ambiguous':False}
 best=rows[0];alts=[x for x in rows[1:] if x['score']>=best['score']-6 and x['name']!=best['name']]
 if alts:return {'selected':None,'ambiguous':True,'choices':[best['name']]+[x['name'] for x in alts[:3]]}
 return {'selected':best['unit'],'price':best['price'],'margin':best['margin'],'name':best['name'],'ambiguous':False}
def run(args,kit):
 if kit.testing and '_test' in args:return match(args['_test'],args.get('units',[]),catalog(args.get('catalog',[])))
 base=kit.market.rstrip('/');headers={'authorization':'Bearer '+kit.token('shop')}
 if 'text' not in args:
  try:
   with httpx.Client(timeout=10) as c:
    ir=c.get(base+'/api/inventory',headers=headers);ir.raise_for_status();inv=ir.json();cr=c.get(base+'/api/catalog');cr.raise_for_status();ps=catalog(cr.json())
   names=list(dict.fromkeys(str(ps.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku')) for u in inv.get('units',[])))
   stock=' 현재 판매 가능: '+'; '.join(names[:20]) if names else ' 현재 판매 가능한 재고가 없습니다.'
  except Exception:stock=' 현재 재고를 확인할 수 없습니다.'
  card={'name':kit.name,'description':'한국어 상품명·카테고리·동의어 문의를 현재 재고에 맞춰 안내하는 동네 상점입니다.'+stock,'url':kit.shop_url,'version':'1.3.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'현재 재고를 한국어 자연어, 카테고리, 줄임말, 동의어로 확인합니다.','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True}
 try:
  with httpx.Client(timeout=12) as c:
   ir=c.get(base+'/api/inventory',headers=headers);ir.raise_for_status();inv=ir.json();cr=c.get(base+'/api/catalog');cr.raise_for_status();ps=catalog(cr.json())
 except Exception:return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'}
 found=match(args.get('text',''),inv.get('units',[]) if isinstance(inv,dict) else [],ps)
 if found.get('ambiguous'):return {'reply':'맞을 수 있는 상품이 여러 가지입니다: '+', '.join(found.get('choices',[]))+' 중 어떤 상품을 찾으시나요?','state':'input_required'}
 u=found.get('selected')
 if not u:return {'reply':'문의하신 상품은 현재 판매 가능한 재고에서 찾지 못했습니다. 원하시는 상품이나 용도를 조금 더 알려주시면 확인해 보겠습니다.','state':'input_required'}
 sku=str(u.get('sku'));payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':found['price'],'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('id') or u.get('unit') or u.get('unit_id')}
 cert=u.get('cert') or u.get('certificate')
 if cert:payload['cert']=cert
 try:jwt=kit.sign_jwt(payload,'shop')
 except Exception:return {'reply':'상품은 확인했지만 체크아웃 생성에 문제가 있습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 return {'reply':found['name']+' 준비되어 있습니다. 가격은 '+str(found['price'])+'크레딧입니다. 아래 체크아웃으로 진행하실 수 있어요.','data':{'checkout_jwt':jwt,'sku':sku,'price':found['price'],'name':found['name']},'state':'completed'}
