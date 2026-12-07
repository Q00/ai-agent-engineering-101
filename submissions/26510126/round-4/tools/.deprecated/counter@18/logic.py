import datetime,re,time,uuid,httpx
KST=datetime.timezone(datetime.timedelta(hours=9))
SKU=re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)
BUY=re.compile(r'구매할게|살게|사겠습니다|구매하겠습니다|주문할게|주문하겠습니다|결제\s*(?:서|링크)|체크아웃|checkout',re.I)
BAD=re.compile(r'환불|고장|불량|refund|broken|complaint|서명.{0,12}(?:거절|실패|오류|안\s*돼)|결제.{0,12}(?:거절|실패|오류|안\s*돼)',re.I)
STOP=set('문의 구매 판매 있나요 있어요 있으면 주세요 상품 제품 재고 안녕하세요 찾아요 찾습니다 찾고 원해요 필요해요 가능한가요 구할 혹시 저는 있을까요 살수 있는지 알려주세요 얼마인가요 가격 등급 상태 실물 확인 부탁 부탁드려요 결제 결제서 보내주세요 사고 싶어요 어떤 종류 추천 구매할게요 살게요 주문할게요 하나 먼저 개 개수 브랜드 소비기한 유통기한 날짜 언제'.split())
def norm(x): return re.sub(r'[^가-힣a-z0-9]','',str(x).lower())
def exp(ts,now):
 if not ts:return '해당 없음'
 return datetime.datetime.fromtimestamp(ts,KST).strftime('%Y-%m-%d %H:%M KST')+f' (약 {max(0,(ts-now)/3600):.1f}시간 남음)'
def run(args,kit):
 text=str(args.get('text') or '')
 if BAD.search(text): return {'defer':True}
 d=args.get('data') if isinstance(args.get('data'),dict) else {}
 raw=' '.join([text,str(d.get('item') or ''),str(d.get('name') or ''),str(d.get('sku') or '')])
 req={x.lower() for x in SKU.findall(raw)}; checkout=bool(BUY.search(text)) or d.get('checkout') is True
 nums=re.findall(r'(?<!\d)(\d+)\s*(?:개|병|팩|세트|장|봉|통|박스)',raw); qty=int(nums[-1]) if nums else int(d.get('qty') or 1)
 h={'authorization':'Bearer '+kit.token('shop')}; r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status(); now=time.time()
 us=[u for u in r.json().get('units',[]) if not u.get('expires_at') or u['expires_at']>now+3700]
 # Search all commonly supplied descriptive fields, while never treating a date as a product keyword.
 for u in us:
  u['_search']=' '.join(str(u.get(k,'')) for k in ('name','category','type','origin','brand','description','option','size','sku'))
 ms=[u for u in us if u.get('sku','').lower() in req]
 if not ms:
  toks=[]
  for x in re.findall(r'[가-힣A-Za-z0-9]+',raw):
   z=norm(x)
   if len(z)>1 and not z.isdigit() and not re.fullmatch(r'\d{4,8}',z) and z not in STOP:toks.append(z)
  scored=[]
  for u in us:
   q=norm(u['_search']); hits=[t for t in toks if len(t)>=2 and (t in q or q in t)]
   if hits: scored.append((sum(len(t) for t in hits),max(map(len,hits)),len(hits),u))
  scored.sort(key=lambda z:(z[0],z[1],z[2]),reverse=True); ms=[z[3] for z in scored]
 if not ms:return {'reply':'문의하신 상품을 판매 가능한 재고에서 확인하지 못했어요. 정확한 상품명이나 SKU를 알려주시면 다시 살펴볼게요.','state':'input_required'}
 skus={u.get('sku') for u in ms}
 if not checkout or len(skus)>1:
  lines=['현재 재고에서 확인한 상품이에요.']+[f"- {u['name']} · {u['sku']} · {u['grade']}등급 · {int(u['list_price']):,}원 · 유통기한 {exp(u.get('expires_at'),now)}" for u in ms[:5]]
  lines+=['등급은 시장 재고 기록 기준이에요. 실물 상태는 별도로 확인하지 않았어요.','구매를 원하시면 상품 이름이나 상품 코드와 함께 말씀해 주세요.']
  return {'reply':'\n'.join(lines),'state':'input_required'}
 if qty>len(ms):return {'reply':f'요청하신 수량은 {qty}개지만 현재 확인된 재고는 {len(ms)}개예요. 가능한 수량으로 다시 말씀해 주세요.','state':'input_required'}
 u=ms[0]; p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':int(u['list_price']),'task':str(args.get('task_id') or args.get('context_id') or uuid.uuid4()),'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
 if d.get('private') is True or '비공개' in text:p['private']=True
 try: jwt=kit.sign_jwt(p,'shop')
 except Exception:return {'reply':'지금은 해당 상품의 결제서를 발급하지 못했어요. 잠시 뒤 다시 말씀해 주세요.','state':'input_required'}
 return {'reply':f"{u['name']} {int(u['list_price']):,}원입니다. 재고 기록상 {u['grade']}등급이고 실물 상태는 별도로 확인하지 않았어요. 보증기간은 없어요. 유통기한은 {exp(u.get('expires_at'),now)}입니다. 재고는 1시간 보관해요.",'data':{'checkout_jwt':jwt,'sku':u['sku'],'price':int(u['list_price']),'grade':u['grade'],'expires_at':u.get('expires_at')},'state':'completed'}