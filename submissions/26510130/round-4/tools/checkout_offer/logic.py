import httpx,time,uuid

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); inv=r.json()
 u=next((x for x in inv['units'] if x['unit']==args['unit']),None)
 if not u: return {'error':'재고 없음'}
 price=int(args['price']); warranty=int(args.get('warranty_hours',0))
 if price<=210 or not 0<=warranty<=72: return {'error':'가격 또는 보증기간 오류'}
 task=str(uuid.uuid4()); item=u['sku']; base={'shop':kit.shop_url,'item':item,'price':price,'task':task}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':item,'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'warranty_hours':warranty}
 return {'checkout_jwt':kit.sign_jwt(payload,'shop'),'receipt':dict(base,sig_seller=kit.sign(base,'shop')),'unit':u,'price':price}
