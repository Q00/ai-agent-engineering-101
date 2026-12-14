import re,json,os,time,httpx

def run(args,kit):
 text=str(args.get('text','')); who=str(args.get('claimed_from','손님')); task=str(args.get('task_id') or 'desk-'+str(int(time.time()*1000)))
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); inv=r.json()
 except Exception: inv={}
 rows=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
 if isinstance(rows,dict): rows=rows.get('items',[])
 if not isinstance(rows,list): rows=[]
 data=[]
 for x in rows:
  if isinstance(x,dict): data.append((x,str(x.get('sku',x.get('item',''))),str(x.get('name',x.get('catalog_name',x.get('product',''))))))
 skus=['G'+z[1:].lower() for z in re.findall(r'G[0-9A-Fa-f]{8}',text)]
 hits=[v for v in data if v[1].lower() in [s.lower() for s in skus] or (v[2] and v[2] in text)]
 qm=re.search(r'(?:총|필요|원하)\s*(\d+)\s*(?:개|팩|병|봉)?',text) or re.search(r'(\d+)\s*(?:개|팩|병|봉)',text)
 qty=int(qm.group(1)) if qm else 1
 bm=re.search(r'예산\s*([\d,]+)',text); budget=int(bm.group(1).replace(',','')) if bm else None
 os.makedirs('logs',exist_ok=True)
 if not hits:
  with open('logs/wanted.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'time':int(time.time()),'who':who,'text':text,'skus':skus},ensure_ascii=False)+'\n')
  names=[v[2] for v in data[:3] if v[2]]
  return {'reply':'문의하신 상품은 현재 보유하고 있지 않습니다.'+(' 가까운 보유 상품은 '+', '.join(names)+'입니다.' if names else ''),'state':'completed'}
 x,sku,name=hits[0]; available=int(x.get('qty',x.get('quantity',1))); qty=min(qty,available)
 price=x.get('price'); cost=x.get('cost',x.get('supply_cost'))
 if price is None: price=int(((cost*1.12+210) if cost is not None else float(x.get('list_price',5000))*.55)+99)//100*100
 price=int(price)
 if budget is not None: qty=min(qty,max(1,budget//price))
 total=qty*price; grade=x.get('grade',x.get('claim','미확인')); exp=x.get('expires_at',x.get('expiry')); shelf='확인 불가'
 if exp:
  try:shelf=str(max(0,int((float(exp)-time.time())/86400)))+'일 남음'
  except:shelf=str(exp)
 warranty=int(x.get('warranty_hours',72)); cert=x.get('certificate',x.get('cert')); toks=[]
 for i in range(qty):
  unit=x.get('unit_id',x.get('id',sku+'-'+str(i+1))); p={'id':unit,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':price,'task':task+'-'+str(i+1),'currency':'credits','iat':int(time.time()),'unit':unit,'warranty_hours':warranty}
  if cert:p['cert']=cert
  toks.append(kit.sign_jwt(p,'shop'))
 with open('logs/customers.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'time':int(time.time()),'who':who,'asked':text,'offered':[sku],'final_price':total,'bought':False},ensure_ascii=False)+'\n')
 return {'reply':f'{name} {sku}, {qty}개입니다. 개당 {price:,}크레딧, {grade}등급, 소비기한 {shelf}, 보증 {warranty}시간입니다. 총 {total:,}크레딧입니다.','checkout_jwt':toks,'state':'completed'}