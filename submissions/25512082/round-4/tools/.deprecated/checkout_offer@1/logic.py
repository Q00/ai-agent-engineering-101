import httpx,json,os,time,uuid
def run(args,kit):
 price=int(args['price']); profit=int(args['min_profit']); sku=args['sku']
 if price<=0 or profit<0: return {'error':'invalid price or profit'}
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); inv=r.json()
 try:
  with open('offers.json',encoding='utf-8') as f: offers=json.load(f)
 except FileNotFoundError: offers={}
 now=int(time.time()); offers={k:v for k,v in offers.items() if v>now}
 candidates=[u for u in inv.get('units',[]) if u.get('sku')==sku and u.get('unit') not in offers and (not u.get('expires_at') or u['expires_at']>now+3600)]
 if not candidates: return {'error':'no unreserved stock'}
 u=min(candidates,key=lambda x:x['cost']); net=price-price//100-210-int(u['cost'])
 if net<profit: return {'error':'profit below minimum','net':net}
 ident=str(uuid.uuid4()); payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':ident,'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
 jwt=kit.sign_jwt(payload,'shop'); offers[u['unit']]=now+600
 with open('offers.json','w',encoding='utf-8') as f: json.dump(offers,f)
 return {'checkout_jwt':jwt,'payload':payload,'net_before_storage':net,'reservation_seconds':600}
