import re,time,uuid,httpx,math

def num(v):
 try:
  x=float(v); return x if math.isfinite(x) else None
 except: return None

def run(a,kit):
 t=str(a.get('text') or ''); d=a.get('data') or {}
 s=str(d.get('sku') or d.get('item') or '').strip()
 if not s:
  m=re.search(r'([A-Za-z][A-Za-z0-9_.-]{5,}|생수|물|김치|커피|귀리)',t,re.I); s=m.group(1) if m else ''
 if not s:return {'state':'rejected','reply':'상품명 또는 SKU를 확인해 주세요.'}
 g=str(d.get('grade') or d.get('claim') or '').upper()
 if not g:
  m=re.search(r'([ABC])\s*등급',t,re.I); g=m.group(1).upper() if m else ''
 q=d.get('qty',d.get('quantity',1)); m=re.search(r'(\d+)\s*(?:개|병|팩|봉|ea)',t,re.I)
 if m:q=m.group(1)
 try:q=int(q)
 except:return {'state':'rejected','reply':'수량을 확인해 주세요.'}
 if q!=1:return {'state':'rejected','reply':'안전상 한 번에 정확히 1개만 주문할 수 있습니다.'}
 offer=d.get('price',d.get('offer',d.get('offered_price')))
 if offer is None:
  m=re.search(r'(?:가격|제안|offer)\s*[:=]?\s*(\d+)',t,re.I); offer=m.group(1) if m else None
 offer=num(offer) if offer is not None else None
 try:
  if kit.testing:
   us=[{'sku':'G00b8acf0','name':'생수','unit':'u1','grade':'C','cert':'c1','cost':2415,'kind':'food','supplied_at':time.time()}]; rate=.01; fixed=210
  else:
   h={'authorization':'Bearer '+kit.token('shop')}; cj=httpx.get(kit.market+'/api/chain',timeout=15).json(); bps=num(cj.get('market_fee_bps')); nc=num(cj.get('network_fee_credits'))
   rate=bps/10000 if bps is not None else num(cj.get('seller_fee_rate')); fixed=nc//2 if nc is not None else num(cj.get('seller_fee_fixed'))
   us=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15).json().get('units',[])
  if rate is None or fixed is None or rate<0 or rate>=1 or fixed<0:return {'state':'rejected','reply':'판매 수수료를 검증할 수 없습니다.'}
 except:return {'state':'rejected','reply':'재고 또는 수수료를 확인할 수 없습니다.'}
 now=time.time(); ms=[]
 for u in us:
  if str(u.get('sku','')).strip().lower()!=s.lower() and str(u.get('name','')).strip()!=s:continue
  if g and str(u.get('grade','')).upper()!=g:continue
  cost=num(u.get('cost')); supplied=num(u.get('supplied_at')); exp=num(u.get('expires_at'))
  if cost is None or cost<0 or supplied is None or supplied>now+60 or (exp is not None and (exp<=now or exp<supplied)) or not u.get('unit') or not u.get('cert'):continue
  kind=str(u.get('kind') or u.get('category') or '').lower()
  key='expenses' if kind in ('food','식품','perishable') else ('storage_cost' if 'storage_cost' in u else 'storage_fee')
  expense=num(u.get(key))
  if expense is None and kind in ('food','식품','perishable'): expense=0
  if expense is None or expense<0:continue
  age=now-supplied; margin=.10 if age<21600 else (.05 if age<43200 else (.01 if age<86400 else 0))
  if exp is not None and exp-now<=43200:margin=0
  price=math.ceil((cost+expense+cost*margin+fixed)/(1-rate)); net=price-math.floor(price*rate)-fixed-cost-expense
  if net>=0:ms.append((u,price,net))
 if not ms:return {'state':'rejected','reply':'유효하고 손실 없는 재고가 없습니다.'}
 u,price,net=min(ms,key=lambda x:(x[0]['cost'],str(x[0]['unit'])))
 if offer is not None and offer<price:return {'state':'rejected','reply':f'제안가가 안전 최저가 {price}크레딧보다 낮습니다.'}
 listed=d.get('advertised_price')
 if listed is not None and num(listed)!=price:return {'state':'rejected','reply':'게시 가격과 현재 검증 가격이 일치하지 않습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(a.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(now),'unit':u['unit'],'claim':str(u['grade']).upper(),'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {p['claim']}등급 {price}크레딧으로 주문 가능합니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}