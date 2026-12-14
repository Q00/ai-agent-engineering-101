import json,re,time,os,httpx

def run(args,kit):
 t=str(args.get('text','')); now=int(time.time())
 if any(x in t for x in ('환불','불만','미수령','못 받','받지 못')): return {'defer':True}
 os.makedirs('data',exist_ok=True)
 try:
  x=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json(); inv=x if isinstance(x,list) else x.get('inventory',x.get('items',[]))
 except: inv=[]
 used=set()
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   z=json.loads(l)
   if z.get('type')=='reservation' and z.get('reserved_until',0)>now: used.add(str(z.get('unit')))
 except: pass
 words=re.findall(r'[가-힣A-Za-z0-9·]+',t); chosen=None
 for u in inv:
  s=' '.join(str(u.get(k,'')) for k in ('name','product_name','sku','item','category'))
  if words and not any(w in s for w in words): continue
  unit=str(u.get('unit_id',u.get('unit',u.get('id','')))); grade=str(u.get('grade','')).upper()
  if not unit or unit in used or grade not in ('A','B'): continue
  try:
   cost=int(float(u.get('cost',u.get('unit_cost',0)))); listed=int(float(u.get('list_price',u.get('price',0)))); exp=u.get('expires_at','확인 필요')
   if exp!='확인 필요' and float(exp)<=now: continue
  except: continue
  price=min(listed,max(cost+1,cost+int(cost*.05)+1))
  if listed and price<=listed: chosen=(u,unit,price,exp); break
 if not chosen:return {'reply':'현재 조건에 맞는 A·B등급 상품을 확인하지 못했습니다.','state':'input_required'}
 u,unit,price,exp=chosen; sku=str(u.get('sku',u.get('item',u.get('id','')))); name=u.get('name',u.get('product_name',sku)); grade=str(u.get('grade','')); q='q-'+str(now)+'-'+unit
 with open('data/book.jsonl','a',encoding='utf-8') as f:
  f.write(json.dumps({'type':'quote','quote_id':q,'sku':sku,'unit':unit,'price':price,'expires_at':now+300},ensure_ascii=False)+'\n'); f.write(json.dumps({'type':'reservation','quote_id':q,'unit':unit,'reserved_until':now+300},ensure_ascii=False)+'\n')
 p={'id':q,'shop':'아마-ZONE','shop_url':kit.shop_url,'item':sku,'price':price,'task':'checkout-'+q,'currency':'credits','iat':now,'unit':unit,'cert':u.get('cert',u.get('certificate')),'claim':grade,'warranty_hours':0}
 jwt=kit.sign_jwt(p,'shop')
 return {'reply':f'{name} · {grade}등급 · 유통기한 {exp} · 가격 {price}크레딧입니다.','data':{'checkout_jwt':jwt,'quote_id':q,'item':sku,'unit':unit,'price':price,'claim':grade,'expires_at':now+300},'state':'completed'}