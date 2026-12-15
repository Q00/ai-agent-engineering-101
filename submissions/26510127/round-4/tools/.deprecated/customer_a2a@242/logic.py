import re,time,uuid,httpx

def run(args,kit):
 t=str(args.get('text',''))
 x=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
 raw=x.get('inventory',x.get('items',x)) if isinstance(x,dict) else x
 rows=[]
 def walk(v,key=''):
  if isinstance(v,list):
   for z in v: walk(z,key)
  elif isinstance(v,dict):
   if any(k in v for k in ('sku','item','name','product_name','productName','category','units','stock','quantity','unit_id')): rows.append((v,key))
   else:
    for k,z in v.items(): walk(z,str(k))
  elif key: rows.append(({'sku':key,'quantity':v},key))
 walk(raw)
 def ws(v): return set(re.findall(r'[가-힣]{2,}',str(v)))
 matches=[]
 for q,key in rows:
  p=q.get('product') if isinstance(q.get('product'),dict) else {}
  sku=str(q.get('sku',q.get('item',p.get('sku',key)))).strip()
  name=str(q.get('name',q.get('product_name',q.get('productName',p.get('name','')))))
  cat=str(q.get('category',p.get('category','')))
  blob=' '.join(str(v) for v in q.values())+' '+name+' '+cat
  units=q.get('units',q.get('stock',q.get('quantity',p.get('units',1))))
  if isinstance(units,dict): units=list(units.values())
  if not isinstance(units,list): units=[{'id':str(i),'grade':q.get('grade',p.get('grade','A'))} for i in range(max(0,int(units or 0)))]
  norm=[u if isinstance(u,dict) else {'id':str(u),'grade':q.get('grade',p.get('grade','A'))} for u in units]
  if norm and ((sku and sku.lower() in t.lower()) or ws(blob)&ws(t)): matches.append((q,p,sku,name,norm))
 if not matches:
  cats=[]
  for q,key in rows:
   c=str(q.get('category',''))
   if c and c not in cats: cats.append(c)
  return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
 q,p,sku,name,units=matches[0]
 units.sort(key=lambda u:{'A+':0,'A':1,'B':2,'C':3}.get(str(u.get('grade',q.get('grade',p.get('grade','A')))),9))
 u=units[0]; grade=str(u.get('grade',q.get('grade',p.get('grade','A'))))
 lp=int(q.get('list_price',q.get('price',p.get('list_price',p.get('price',1000)))))
 ask=max(300,lp*60//100); floor=max(300,lp*35//100)
 nums=[int(z.replace(',','')) for z in re.findall(r'\d[\d,]*',t)]
 price=nums[-1] if nums and floor<=nums[-1]<=ask else ask
 out={'reply':f'{name} {len(units)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','state':'completed'}
 if re.search(r'살게|살께|구매|결제|체크아웃|checkout|동의|진행|주문',t,re.I):
  pld={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':str(u.get('id',u.get('unit_id',''))),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
  out['data']={'checkout_jwt':kit.sign_jwt(pld,'shop')}
 return out
