import httpx,json,time,uuid,hashlib,base64

def b64d(s): return base64.urlsafe_b64decode(s+'='*((4-len(s)%4)%4))
def run(args,kit):
 start=time.time(); t=args.get('text',''); sku=args.get('sku'); grade=args.get('grade'); qty=args.get('qty'); price=args.get('price'); confirm=args.get('confirm') is True
 intent=args.get('intent') is True or any(x in t for x in ('구매','주문','결제'))
 if not sku or not isinstance(sku,str) or grade not in ('A','B','C') or qty!=1 or not isinstance(price,int) or price<=0 or not intent: return {'defer':True}
 if not confirm: return {'reply':'SKU, 등급, 수량 1개, 가격과 구매 확정을 명시해 주세요.','state':'input_required'}
 if kit.testing: return {'error':'test mode: issuance disabled','state':'rejected'}
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); body=r.json(); units=body.get('units',body if isinstance(body,list) else [])
 try:
  with open('offers.json') as f: offers=json.load(f)
 except Exception: offers={}
 now=int(time.time()); candidates=[]
 for u in units:
  if u.get('sku')!=sku or u.get('grade')!=grade or not u.get('unit') or u['unit'] in offers: continue
  if u.get('expires_at') and int(u['expires_at'])<=now+3600: continue
  listed=u.get('price',u.get('sell_price',u.get('listing_price')))
  if listed is None: continue
  try: listed=int(listed)
  except Exception: continue
  if price==listed: candidates.append(u)
 if not candidates: return {'error':'price, grade, or unreserved stock mismatch','state':'rejected'}
 u=min(candidates,key=lambda x:int(x.get('cost',0))); ident=str(uuid.uuid4()); payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':ident,'currency':'credits','iat':now,'unit':u['unit'],'cert':u.get('cert'),'claim':grade,'warranty_hours':0}; jwt=kit.sign_jwt(payload,'shop'); parts=jwt.split('.')
 try:
  if len(parts)!=3 or json.loads(b64d(parts[1]))!=payload or len(b64d(parts[2]))<64: return {'error':'JWT integrity verification failed','state':'rejected'}
 except Exception: return {'error':'JWT integrity verification failed','state':'rejected'}
 offers[u['unit']]={'created_at':now,'sku':sku,'grade':grade,'price':price,'jwt_sha256':hashlib.sha256(jwt.encode()).hexdigest()}
 with open('offers.json','w') as f: json.dump(offers,f)
 return {'reply':'결제서를 전달합니다.','data':{'checkout_jwt':jwt,'payload':payload,'jwt_sha256':hashlib.sha256(jwt.encode()).hexdigest(),'unit':u['unit'],'response_ms':round((time.time()-start)*1000,2)},'state':'completed'}
