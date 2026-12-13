import httpx,uuid,time,re

def run(args,kit):
 d=args.get('data') or {}; t=str(args.get('text') or ''); req=d.get('sku') or d.get('item')
 if not req:
  for k,v in [('생수','water'),('물','water'),('쌀','rice'),('계란','egg'),('달걀','egg'),('김치','kimchi'),('차','tea'),('두부','tofu')]:
   if k in t: req=v; break
 if not req:return {'state':'rejected','reply':'상품명을 확인할 수 없습니다.'}
 g=d.get('grade') or d.get('claim'); m=re.search(r'([ABCabc])\s*등급',t); g=(g or (m.group(1) if m else '')).upper() or None
 m=re.search(r'(\d+)\s*(?:개|병|봉|팩|개입)',t); qty=int(d.get('qty') or d.get('quantity') or (m.group(1) if m else 1))
 if kit.testing: us=[{'sku':'water','unit':'W-C-001','grade':'C','cert':'cert-c','price':2850,'cost':2500,'name':'생수','expires_at':'2099-01-01'},{'sku':'water','unit':'W-B-001','grade':'B','cert':'cert-b','price':3100,'cost':2700,'name':'생수','expires_at':'2099-01-01'}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();us=r.json()['units']
 def ok(u):
  e=u.get('expires_at') or u.get('expiry')
  return req.lower() in (str(u.get('sku',''))+' '+str(u.get('name',''))).lower() and (not g or str(u.get('grade','')).upper()==g) and (not e or str(e)[:10]>=time.strftime('%Y-%m-%d')) and int(u.get('quantity',u.get('qty',1)))>=qty
 u=next((x for x in us if ok(x)),None)
 if not u:return {'state':'rejected','reply':'요청하신 상품이나 등급의 유효한 재고가 없습니다.'}
 p=int(args.get('price') or u.get('price') or u.get('sale_price') or 0); c=int(u.get('cost',u.get('unit_cost',0)) or 0)
 if p<=c:return {'state':'rejected','reply':'원가 이하 상품은 checkout을 발급할 수 없습니다.'}
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {qty}개, 개당 {p}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
