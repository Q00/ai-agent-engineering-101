import httpx,uuid,time,re

def run(args,kit):
 text=str(args.get('text') or '')
 data=args.get('data') or {}
 if not isinstance(data,dict): data={}
 qty=int(data.get('qty',data.get('quantity',1)) or 1)
 if qty<1:return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
 grade=data.get('grade')
 m=re.search(r'([ABC])\s*등급',text,re.I)
 if m: grade=m.group(1).upper()
 sku=data.get('sku') or data.get('item')
 if sku: sku=str(sku).lower()
 if kit.testing:
  units=[{'sku':'water-500-c','unit':'unit-c-1','grade':'C','cert':'cert-c','expires_at':'2099-12-31','cost':1800},{'sku':'water-500-b','unit':'unit-b-1','grade':'B','cert':'cert-b','expires_at':'2099-12-31','cost':2000}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json()['units']
 today=time.strftime('%Y-%m-%d',time.gmtime()); found=[]
 for u in units:
  us=str(u.get('sku','')).lower(); g=str(u.get('grade','')).upper()
  if u.get('expires_at') and str(u['expires_at'])<today: continue
  if sku and sku not in us: continue
  if not sku and not any(x in (text+' '+str(data)).lower() for x in ('생수','물','water')): continue
  if grade and g!=str(grade).upper(): continue
  found.append(u)
 if len(found)<qty:return {'state':'rejected','reply':'요청하신 재고가 없습니다.'}
 u=found[0]; g=str(u['grade']).upper(); price=int(data.get('price') or {'C':2850,'B':3100,'A':3400}.get(g,2850)); cost=int(u.get('cost',u.get('unit_cost',0)))
 if price<=cost:return {'state':'rejected','reply':'판매 가격이 원가 이하입니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {qty}개, 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}