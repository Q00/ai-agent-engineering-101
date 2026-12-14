import json,re,os,time,urllib.request

def run(args,kit):
 text=str(args.get('text','')); who=str(args.get('claimed_from') or 'unknown'); now=int(time.time())
 req=urllib.request.Request(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
 try:
  with urllib.request.urlopen(req,timeout=5) as r: data=json.loads(r.read().decode())
 except Exception:
  return {'reply':'죄송합니다. 재고를 잠시 확인하지 못했습니다. 상품명이나 SKU를 다시 보내 주세요.','state':'completed'}
 rows=data.get('items',data.get('inventory',data if isinstance(data,list) else [])); rows=list(rows.values()) if isinstance(rows,dict) else rows
 qs=[x.upper() for x in re.findall(r'G[0-9A-Fa-f]{8}',text)]
 words=['콩나물','취나물','부추','방울토마토','가자미','돼지고기 찌개용','돼지고기','쌀 20kg','쌀','보리차','생수','계란','라면','우유','두부','사과','배','스파게티']
 qs += [w for w in words if w in text]
 def get(x,*keys):
  for k in keys:
   if isinstance(x,dict) and x.get(k) is not None:return x[k]
  return None
 found=None
 for q in qs:
  for x in rows:
   sku=str(get(x,'sku','SKU') or '').upper(); name=str(get(x,'name','catalog_name','product_name','item_name') or '')
   if q==sku or q==name or q in name: found=x; break
  if found: break
 os.makedirs('logs',exist_ok=True); os.makedirs('customers',exist_ok=True)
 with open('logs/customers.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'time':now,'who':who,'asked':text},ensure_ascii=False)+'\n')
 if not found:
  asked=qs[0] if qs else text[:80]
  with open('logs/wanted.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'time':now,'customer':who,'asked':asked},ensure_ascii=False)+'\n')
  names=[str(get(x,'name','catalog_name','product_name','item_name')) for x in rows[:3]]
  return {'reply':f'요청하신 {asked} 상품은 현재 보유하지 않습니다. 가까운 보유 상품은 {", ".join(names) if names else "없습니다"}입니다.','state':'completed'}
 sku=str(get(found,'sku','SKU')); name=str(get(found,'name','catalog_name','product_name','item_name') or sku); price=get(found,'price','selling_price','list_price'); grade=get(found,'grade','current_grade') or '확인 필요'; shelf=get(found,'shelf_life_left','shelf_life','expires_in','expiry') or '확인 필요'; warranty=get(found,'warranty','warranty_hours') or 72
 payload={'id':who,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id') or 'desk-'+str(now),'currency':'credits','iat':now,'unit':get(found,'unit','unit_id','id'),'cert':get(found,'cert','certificate'),'claim':get(found,'claim'),'warranty_hours':warranty}
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':f'{name}({sku}) {grade}등급, 잔여 소비기한 {shelf}, 정찰가 {price}크레딧, 보증 {warranty}시간입니다. 인증서: {payload["cert"] or "상품 인증 정보"}. 1개 주문용 checkout_jwt: {jwt}','state':'completed'}