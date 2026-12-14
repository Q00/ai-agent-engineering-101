import httpx,uuid,time,re
def run(args,kit):
 t=str(args.get('text') or '');d=args.get('data') or {}; sku=d.get('sku');g=d.get('grade') or d.get('claim');q=int(d.get('qty') or d.get('quantity') or 1)
 if not sku and any(x in t.lower() for x in ('생수','물','water')): sku='G00b8acf0'
 if not sku:
  m=re.search(r'\bG[0-9a-fA-F]+\b',t);sku=m.group(0) if m else None
 if not sku:return {'state':'rejected','reply':'상품 SKU 또는 생수 상품명이 필요합니다.'}
 for x in 'ABC':
  if re.search(r'(?:등급|grade)\s*'+x,t,re.I):g=x
 if (m:=re.search(r'(\d+)\s*(?:개|병|개입|units?)',t,re.I)):q=max(1,int(m.group(1)))
 if kit.testing: us=[{'sku':'G00b8acf0','unit':'u-test','grade':'C','cert':{'x':1},'expires_at':time.time()+86400}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();us=r.json()['units']
 fs=[u for u in us if str(u.get('sku','')).lower()==sku.lower() and (not g or str(u.get('grade','')).upper()==g.upper()) and (not u.get('expires_at') or float(u['expires_at'])>=time.time())]
 if len(fs)<q:return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족하거나 만료되었습니다.'}
 u=fs[0];gr=str(u.get('grade','C')).upper();pr={'A':3300,'B':3100,'C':2850}.get(gr,2850)
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':pr,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"생수 {gr}등급 1개 {pr}크레딧입니다. 서명된 결제 정보를 전달합니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}