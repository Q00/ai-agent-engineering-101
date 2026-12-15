import json,time,httpx

def run(args,kit):
 t=args.get('text',''); h={'authorization':'Bearer '+kit.token('shop')}
 inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20).json(); units=inv.get('units',inv.get('result',[]))
 hit=next((u for u in units if u.get('sku','').lower() in t.lower() or u.get('name','') in t),None)
 if not hit:
  cat=httpx.get(kit.market+'/api/wholesale/catalog',timeout=20).json(); items=cat.get('result',cat if isinstance(cat,list) else [])
  words=[w for w in t.lower().split() if len(w)>1]; rec=[]
  for x in items:
   if any(w in (x.get('name','')+' '+x.get('category','')).lower() for w in words) and any(u.get('sku')==x.get('sku') for u in units): rec.append(x)
  with open('missed.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'sku':None,'name':t,'category':None,'time':int(time.time())},ensure_ascii=False)+'\n')
  s='; '.join(f"{x.get('sku')} {x.get('name')}" for x in rec[:2])
  return {'reply':'요청 상품은 현재 없습니다.'+(' 대신 재고 상품: '+s if s else ''),'state':'completed'}
 qty=sum(u.get('sku')==hit.get('sku') for u in units); agreed=any(w in t for w in ['구매','살게','주문','결제','구입'])
 if agreed:
  c=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json',timeout=20).json(); wh=c.get('maximum_warranty_hours',c.get('warranty_hours',0)); p={'sku':hit['sku'],'qty':1,'claim':hit.get('grade'),'warranty_hours':wh,'private':True}
  return {'reply':f"{hit['sku']} 주문 접수 준비 완료입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop'),'sku':hit['sku'],'claim':hit.get('grade'),'warranty_hours':wh,'private':True},'state':'completed'}
 return {'reply':f"{hit.get('name')}({hit.get('sku')}) {qty}개, 현재 {hit.get('grade')}등급, {hit.get('list_price')}크레딧입니다.",'state':'completed'}
