import base64,hashlib,json,re,time,uuid,httpx
REVISION='storefront-product-inquiries-v4'
PRODUCTS={'G0026722f':('무타공 클립형 키친타월 걸이',3200,('키친타월걸이','키친타올걸이','행주홀더','papertowelholder')),'G0746760c':('동서 둥굴레차 50T 60g',2750,('둥굴레차','둥글레차','dunggulletea','solomonsealtea')),'Gcab5371f':('이케아 이스타드 지퍼백',3740,('이스타드','지퍼백','이케아지퍼백','istad'))}
PRODUCTS['G08f8a849'] = ('독도사랑 새청무 쌀 5kg', 12500, ('독도사랑새청무쌀5kg', '독도사랑새청무쌀', '새청무쌀5kg', '새청무5kg'))
BUY=('살게','사겠습니다','사고싶','구매하겠습니다','구매할게','주문할게','주문합니다','구매합니다','하나주세요','1개주세요','결제서주세요','wanttobuy','wouldliketobuy','illtake','checkoutplease')
DECL=('안살','안사','사지않','싶지않','않을','취소',"don't",'donot','cancel')
REQ=re.compile(r'구매하고싶|주문하고싶|결제하고싶|구매부탁|주문부탁|구매해주세요|주문해주세요|구매가능할까요|\b(?:buy|order)\s+(?:one|1)\b',re.I)
def log(a,k,event,**d):
 row={'ts':int(time.time()),'event':event,'task_id':a.get('task_id'),'attempt_id':a.get('_attempt'),'claimed_from':a.get('claimed_from'),**d}
 if k.testing:
  if isinstance(a.get('mock_events'),list):a['mock_events'].append(row)
 else:
  try:
   with open('logs/sales-attempts.jsonl','ab') as f:f.write((json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n').encode())
  except OSError: pass
def inv(a,k):
 if k.testing:return (a.get('mock_inventory') or {}).get('units',[])
 r=httpx.get(k.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+k.token('shop')},timeout=15);r.raise_for_status();return r.json()['units']
def run(a,k):
 if a.get('op')=='revision':return {'revision':REVISION}
 a=dict(a);a['_attempt']=uuid.uuid4().hex;log(a,k,'inquiry_received');text=str(a.get('text') or '');low=''.join(text.casefold().split());d=a.get('data') if isinstance(a.get('data'),dict) else {};sku=d.get('sku');acceptable=d.get('acceptable')
 if any(x in low for x in DECL):log(a,k,'purchase_declined');return {'reply':'알겠습니다. 다른 상품 문의도 가능합니다.','state':'input_required'}
 if isinstance(sku,str) and sku not in PRODUCTS:log(a,k,'unsupported_sku');return {'reply':'취급하지 않는 상품 코드입니다.','state':'input_required'}
 req=[sku] if isinstance(sku,str) and sku else ([x for x in PRODUCTS if x in acceptable] if isinstance(acceptable,list) else [c for c,(_,_,als) in PRODUCTS.items() if c.casefold() in low or any(x in low for x in als)])
 purchase=bool(re.search(r'결제서(?:를)?(?:발급|보내|주실|주세요|부탁)|체크아웃|checkout',low) or REQ.search(low) or REQ.search(text) or any(x in low for x in BUY) or (not low and bool(sku or acceptable)))
 if purchase:log(a,k,'purchase_requested',candidate_skus=req)
 qs=[]
 if 'quantity' in d:qs.append(str(d['quantity']))
 m=re.search(r'(-?\d+(?:\.\d+)?)\s*(?:개|units?\b)',text,re.I)
 if m:qs.append(m.group(1))
 if re.search(r'(두|둘|세|셋|네|넷|다섯|여섯|일곱|여덟|아홉|열)\s*개',text):qs.append('multiple')
 if purchase and any(q!='1' for q in qs):log(a,k,'checkout_failed',reason='unsupported_quantity');return {'reply':'결제서는 한 번에 1개만 발급합니다.','state':'input_required'}
 try:rows=inv(a,k)
 except Exception as e:return {'reply':'현재 재고 조회가 지연되고 있습니다. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}
 now=int(time.time());av={}
 for r in rows:
  if isinstance(r,dict) and r.get('sku') in PRODUCTS and r.get('unit') and r.get('status') not in ('sold','settled','expired') and r.get('grade')!='expired' and (r.get('expires_at') is None or r['expires_at']>now):av.setdefault(r['sku'],r)
 if not req:return {'reply':'판매 중: '+', '.join(f'{PRODUCTS[c][0]} ({c}) {PRODUCTS[c][1]:,} credits' for c in av)+'. 구매할 상품 하나를 알려주세요.','state':'input_required'}
 code=next((c for c in req if c in av),None)
 if not code:return {'reply':'요청한 상품은 현재 재고가 없습니다.','state':'input_required'}
 name,price,_=PRODUCTS[code];row=av[code]
 if not purchase:return {'reply':f'{name}은 현재 재고가 있고 1개 {price:,} credits입니다. 인증 재고 등급은 {row.get("grade") or "미기재"}, 유통기한은 {row.get("expires_at") or "미기재"}, 보증은 {row.get("warranty_hours") or "미기재"}입니다.','state':'input_required'}
 cid='checkout-'+uuid.uuid4().hex;p={'id':cid,'shop':k.name,'shop_url':k.shop_url,'item':code,'price':price,'task':a.get('task_id') or cid,'currency':'credits','iat':int(time.time()),'unit':row['unit']}
 for z in ('cert','claim','warranty_hours','private'):
  if row.get(z) is not None:p[z]=row[z]
 try:token=k.sign_jwt(p,'shop')
 except Exception:return {'reply':'결제서 발급이 지연되고 있습니다.','state':'input_required'}
 digest=base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()).decode().rstrip('=');log(a,k,'checkout_issued',sku=code,price=price,checkout_id=cid,checkout_hash=digest)
 return {'reply':f'{name} 1개 {price:,} credits의 checkout을 발급했습니다.','data':{'checkout_jwt':token},'state':'completed'}
