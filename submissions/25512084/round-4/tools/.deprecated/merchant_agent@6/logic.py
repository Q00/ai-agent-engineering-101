import httpx,json,re,time,uuid,unicodedata
GROUPS={'생수':['생수','식수','먹는물','병물','미네랄워터','생수병','물'],'우유':['우유','흰우유','밀크'],'두유':['두유','콩물','콩우유'],'주스':['주스','쥬스','과즙'],'음료':['음료','음료수','마실거리'],'커피':['커피','원두'],'차':['녹차','홍차','티백'],'과일':['과일','키위','참다래','바나나','토마토','사과','배'],'채소':['채소','야채','샐러드'],'곡물':['곡물','잡곡','귀리','시리얼','오트밀'],'간식':['간식','과자','스낵','캔디','사탕','젤리','초콜릿'],'견과':['견과','견과류','아몬드','캐슈넛','땅콩'],'떡':['떡','송편','한과'],'소스':['소스','양념','고추장','춘장','고춧가루'],'오일':['기름','오일','식용유','올리브유'],'탕':['탕','갈비탕','찌개'],'생선':['생선','굴비','해산물'],'문어류':['문어','오징어','쭈꾸미','주꾸미'],'커튼':['커튼','커텐','암막'],'소파':['소파','쇼파'],'침구':['침구','이불','침대','토퍼','침대패드','매트리스'],'주방용품':['주방용품','행주','키친타올','키친타월'],'김치':['김치','배추김치','총각김치'],'두부':['두부','순두부','연두부'],'감자':['감자'],'고구마':['고구마'],'디저트':['디저트','마카롱','후식'],'어묵':['어묵','오뎅'],'소금':['소금','천일염'],'가전':['가전','전자제품','충전기','젠더','어댑터'],'세제':['세제','세탁세제'],'위생':['휴지','화장지','물티슈'],'문구':['문구','필기구','펜','노트'],'의류':['옷','의류','양말'],'장난감':['장난감','완구'],'가구':['가구','의자'],'반찬':['반찬','즉석요리','즉석조리'],'유제품':['유제품']}
STOP='있어요 있나요 있습니까 있어 파나요 판매 주세요 살래요 사고싶어요 추천 부탁 혹시 재고 가격 얼마 좀 가능 구매 원해요 싶어요 상품 제품 해주세요 있을까요 구입 주문 문의 알려주세요 찾습니다'.split()
def norm(x): return re.sub(r'[^0-9a-z가-힣]+','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def catalog(raw):
 if isinstance(raw,dict): raw=raw.get('items',raw.get('catalog',[]))
 return {str(x['sku']):x for x in raw if isinstance(x,dict) and x.get('sku')} if isinstance(raw,list) else {}
def terms(s):
 out=[]
 for part in re.split(r'[/|>,·()\[\]{}\s,:;]+',str(s or '')):
  t=norm(part)
  if len(t)>=2 and t not in out:out.append(t)
 return out
def choose(text,units,products):
 raw=unicodedata.normalize('NFKC',str(text or '')).casefold(); q=norm(raw)
 for w in sorted(STOP,key=len,reverse=True):q=q.replace(norm(w),'')
 rows=[]
 for u in units:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku') or '');p=products.get(sku,{});name=str(p.get('name') or u.get('name') or '');cat=str(p.get('category') or u.get('category') or '')
  pn=norm(name);target=norm(name+' '+cat+' '+str(p.get('description') or '')+' '+str(u.get('description') or ''));score=0
  if sku and norm(sku) in norm(raw):score=150
  for t in terms(name):
   if t in q:score=max(score,112 if t in pn else 98)
   elif len(t)>=4 and q and q in t:score=max(score,105)
  if pn and len(q)>=4 and q in pn:score=max(score,125)
  for t in terms(cat):
   if t in q:score=max(score,104)
  for group,words in GROUPS.items():
   hits=[norm(w) for w in words if len(norm(w))>=2 and norm(w) in q]
   if hits and (any(norm(w) in target for w in words) or norm(group) in target):score=max(score,112 if any(h in pn for h in hits) else 101)
  if not score:continue
  price=int(u.get('list_price',p.get('list_price',u.get('price',p.get('price',0)))) or 0);cost=int(u.get('cost',u.get('wholesale_cost',u.get('cost_price',0))) or 0)
  margin=price-price//100-210-cost
  if margin>0:rows.append({'unit':u,'score':score,'price':price,'margin':margin,'name':name,'sku':sku})
 if not rows:return {'selected':None,'ambiguous':False}
 grouped={}
 for r in rows:
  k=(r['sku'],norm(r['name']));old=grouped.get(k)
  if old is None or (r['score'],r['margin'])>(old['score'],old['margin']):grouped[k]=r
 rows=sorted(grouped.values(),key=lambda x:(-x['score'],-x['margin'],x['name']));best=rows[0]
 alts=[x for x in rows[1:] if x['score']>=best['score']-6]
 if alts:return {'selected':None,'ambiguous':True,'choices':list(dict.fromkeys([best['name']]+[x['name'] for x in alts[:3]]))}
 return {'selected':best['unit'],'price':best['price'],'margin':best['margin'],'name':best['name'],'ambiguous':False}
def run(args,kit):
 if kit.testing and '_test' in args:return choose(args['_test'],args.get('units',[]),catalog(args.get('catalog',[])))
 base=kit.market.rstrip('/');headers={'authorization':'Bearer '+kit.token('shop')}
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers=headers);r.raise_for_status();inv=r.json()
   r=c.get(base+'/api/catalog');r.raise_for_status();products=catalog(r.json())
 except Exception:
  if 'text' not in args:return {'card_written':False,'error':'inventory_unavailable'}
  return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if 'text' not in args:
  names=[]
  for u in units:
   if isinstance(u,dict):
    n=str(products.get(str(u.get('sku')),{}).get('name') or u.get('name') or u.get('sku'))
    if n not in names:names.append(n)
  stock=' 현재 판매 가능: '+'; '.join(names[:20]) if names else ' 현재 판매 가능한 재고가 없습니다.'
  card={'name':kit.name,'description':'한국어 자연어 상품명·카테고리·줄임말·동의어 문의에 현재 재고로 응대하는 동네 상점입니다.'+stock,'url':kit.shop_url,'version':'1.5.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'현재 재고를 한국어 자연어, 카테고리, 줄임말, 동의어로 확인하고 유효한 체크아웃을 제공합니다.','tags':['shop','checkout','Korean'],'examples':[{'input':'생수 있어요?','output':'재고가 있으면 가격과 체크아웃을 바로 안내합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'card_written':True,'stock_count':len(units)}
 found=choose(args.get('text',''),units,products)
 if found.get('ambiguous'):return {'reply':'맞을 수 있는 상품이 여러 가지입니다: '+', '.join(found.get('choices',[]))+' 중 원하시는 상품을 알려주세요.','state':'input_required'}
 u=found.get('selected')
 if not u:return {'reply':'말씀하신 조건에 맞는 판매 가능 재고를 찾지 못했습니다. 원하시는 상품이나 용도를 조금 더 알려주시면 확인해 드릴게요.','state':'input_required'}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':str(u.get('sku')),'price':found['price'],'task':'shop-'+str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('id'))}
 for k in ('cert','claim','warranty_hours'):
  if k in u:payload[k]=u[k]
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':found['name']+' 재고 있습니다. 가격은 '+str(found['price'])+'크레딧입니다. 아래 체크아웃으로 구매하실 수 있어요.','data':{'checkout_jwt':jwt},'state':'completed'}
