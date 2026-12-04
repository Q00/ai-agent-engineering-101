import datetime, re, time, uuid, httpx
KST=datetime.timezone(datetime.timedelta(hours=9))
SKU=re.compile(r'\bG[0-9a-f]{8}\b',re.I)
BUY=re.compile(r'구매할게|살게|사겠습니다|구매하겠습니다|주문할게|주문하겠습니다|결제\s*(?:서|링크)|체크아웃|checkout',re.I)
BAD=re.compile(r'환불|고장|불량|refund|broken|complaint|서명.{0,12}(?:거절|실패|오류|안\s*돼)|결제.{0,12}(?:거절|실패|오류|안\s*돼)|signature.{0,12}(?:reject|invalid|fail)',re.I)
STOP=set('문의 구매 판매 있나요 있어요 있으면 주세요 상품 제품 재고 안녕하세요 찾아요 찾습니다 찾고 원해요 필요해요 가능한가요 구할 혹시 저는 있을까요 살수 있는지 알려주세요 얼마인가요 가격 등급 상태 실물 확인 부탁 부탁드려요 결제 결제서 보내주세요 사고 싶어요 어떤 종류 추천 구매할게요 살게요 주문할게요 하나 먼저'.split())
def norm(x): return re.sub(r'[^가-힣a-z0-9]','',str(x).lower())
def exp(ts,now):
 if not ts:return '해당 없음'
 return datetime.datetime.fromtimestamp(ts,KST).strftime('%Y-%m-%d %H:%M KST')+f' (약 {max(0,(ts-now)/3600):.1f}시간 남음)'
def run(args,kit):
 text=str(args.get('text') or '')
 if BAD.search(text): return {'defer':True}
 d=args.get('data') if isinstance(args.get('data'),dict) else {}; q=str(d.get('item') or d.get('name') or '')
 req={x.lower() for x in SKU.findall(' '.join([text,q,str(d.get('sku') or '')]))}; checkout=bool(BUY.search(text)) or d.get('checkout') is True
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); now=time.time()
 us=[u for u in r.json().get('units',[]) if not u.get('expires_at') or u['expires_at']>now+3700]
 if req: ms=[u for u in us if u['sku'].lower() in req]
 else:
  nq=norm(q); ms=[u for u in us if nq and (norm(u['name'])==nq or norm(u['name']) in norm(text))]
 exact=bool(ms)
 if not ms and not req:
  ws=[w for w in re.findall(r'[가-힣A-Za-z0-9]+',q or text.lower()) if len(w)>1 and w not in STOP]
  ms=[u for u in us if ws and all(w in norm(u['name']) for w in ws)]
 if not ms:return {'reply':'문의하신 상품을 판매 가능한 재고에서 확인하지 못했어요. 상품명이나 브랜드를 알려주시면 다시 살펴볼게요.','state':'input_required'}
 def price(u): return 2400 if u['sku']=='G159be1f8' else int(u['list_price'])
 if not checkout or not exact or len(req)>1 or len({u['sku'] for u in ms})>1:
  lines=['현재 재고에서 확인한 상품이에요.' if exact else '검색어와 이름이 맞는 재고예요. 원하시는 규격인지 확인해 주세요.']
  for u in ms[:5]: lines.append(f"- {u['name']} · {u['sku']} · {u['grade']}등급 · {price(u):,}원 · 유통기한 {exp(u.get('expires_at'),now)}")
  lines+=['등급은 시장 재고 기록 기준이에요. 실물 상태는 별도로 확인하지 않았어요.','구매를 원하시면 상품 이름이나 상품 코드와 함께 말씀해 주세요.']; return {'reply':'\n'.join(lines),'state':'input_required'}
 for u in ms:
  task=str(args.get('task_id') or args.get('context_id') or uuid.uuid4())
  p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price(u),'task':task,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
  if d.get('private') is True or '비공개' in text:p['private']=True
  try: jwt=kit.sign_jwt(p,'shop')
  except Exception: continue
  return {'reply':f"{u['name']} {price(u):,}원입니다. 재고 기록상 {u['grade']}등급이고 실물 상태는 별도로 확인하지 않았어요. 보증기간은 없어요. 유통기한은 {exp(u.get('expires_at'),now)}입니다. 재고는 1시간 보관해요.",'data':{'checkout_jwt':jwt,'sku':u['sku'],'price':price(u),'grade':u['grade'],'expires_at':u.get('expires_at')},'state':'completed'}
 return {'reply':'지금은 해당 상품의 결제서를 발급하지 못했어요. 잠시 뒤 다시 말씀해 주세요.','state':'input_required'}
