import httpx,time,json
LIMITS={'G08f8a849':4,'Ge7c7a1f6':2,'G0132317a':2,'G0467ce40':2,'G02595b69':1,'G0011e806':1,'G2b27288a':2,'G07add4b9':1,'G180066f2':1,'Gab7c8b3d':2,'G02f9f99c2':2}
OLD={'G159be1f8','G010b96aa','G00c60e91','Gd0204ca5'}
def run(args,kit):
 skus=args.get('skus',[])
 if not isinstance(skus,list) or not skus:return {'error':'invalid sku'}
 h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=30); r.raise_for_status(); return r.json()
 def quote(sku,qty):
  for _ in range(3):
   r=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=40)
   if r.status_code!=429:return r
   try: wait=float(r.json().get('wait',r.headers.get('retry-after',10)))
   except: wait=10
   time.sleep(min(max(wait,1),120))
  return r
 try:
  units=get('/api/inventory').get('units',[]); cat=get('/api/catalog'); shops=get('/api/shops')
  cat=cat.get('items',cat.get('catalog',[])) if isinstance(cat,dict) else cat; shops=shops.get('shops',[]) if isinstance(shops,dict) else shops
  cm={x['sku']:x for x in cat}
  try: pol=json.load(open('owner_policy.json',encoding='utf8'))
  except: pol={}
  cap=int(pol.get('purchase_limit',pol.get('max_purchase',30000)))
  new=[u for u in units if u.get('sku') not in OLD]; newn=len(new); newcost=sum(float(u.get('cost',0)) for u in new); short=sum(1 for u in new if float(cm.get(u.get('sku'),{}).get('shelf_hours',999999))<=48); out=[]; spent=0
  for sku in skus:
   if sku not in cm: out.append({'sku':sku,'skip':'카탈로그 없음'}); continue
   c=cm[sku]; own=[u for u in units if u.get('sku')==sku]; shelf=float(c.get('shelf_hours') or 999999); qty=min(2,max(0,LIMITS.get(sku,1)-len(own)),max(0,18-newn))
   if shelf<=48: qty=min(qty,max(0,2-short))
   if qty<=0: out.append({'sku':sku,'skip':'재고 한도 또는 SKU 한도'}); continue
   r=quote(sku,qty)
   if r.status_code!=402: out.append({'sku':sku,'status':r.status_code}); continue
   z=r.json(); drawn=z.get('units',[]); total=int(z.get('total',0)); grades=[str(x.get('grade','')).upper() for x in drawn]; competitors=sum(1 for s in shops if (s.get('stock') or {}).get(sku,0)>0); margin=float(c.get('list_price',0))*.99-420-total/qty
   reason=None
   if total>cap or spent+total>100000: reason='매입 금액 한도'
   elif len(drawn)!=qty: reason='견적 수량 오류'
   elif sku!='G08f8a849' and 'C' in grades: reason='C 등급 제외'
   elif newcost+total>250000: reason='원가 합계 한도'
   elif margin<(2500 if shelf<=48 else 1500): reason='예상 순이익 미달'
   if reason: out.append({'sku':sku,'skip':reason,'qty':qty,'total':total}); continue
   p=z.get('pay',{}); tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop'); done=httpx.post(base+'/api/supply',headers=h,json={'quote':z['quote'],'tx_hash':tx},timeout=40); out.append({'sku':sku,'status':done.status_code,'qty':qty,'total':total})
   if not done.is_success: break
   spent+=total; newn+=qty; newcost+=total; short+=qty if shelf<=48 else 0
  json.dump({'results':out,'spent':spent},open('supply_audit.json','w'),ensure_ascii=False); return {'results':out,'spent':spent}
 except Exception as e:return {'error':str(e)}