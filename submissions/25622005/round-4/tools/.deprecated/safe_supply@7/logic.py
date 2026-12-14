import httpx,time,json,statistics
LIMITS={'G08f8a849':4,'Ge7c7a1f6':2,'G0132317a':2,'G0467ce40':2,'G02595b69':1,'G0011e806':1,'G2b27288a':2,'G07add4b9':1,'G180066f2':1,'Gab7c8b3d':2,'G02f9f99c2':2}
OLD={'G159be1f8','G010b96aa','G00c60e91','Gd0204ca5'}
def run(args,kit):
 skus=args.get('skus',[])
 if not isinstance(skus,list) or not skus:return {'error':'invalid sku'}
 h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=30); r.raise_for_status(); return r.json()
 def post(p,j): return httpx.post(base+p,headers=h,json=j,timeout=40)
 try:
  units=get('/api/inventory').get('units',[]); cat=get('/api/catalog'); shops=get('/api/shops')
  if isinstance(cat,dict):cat=cat.get('items',cat.get('catalog',[]))
  if isinstance(shops,dict):shops=shops.get('shops',[])
  cm={x['sku']:x for x in cat}; policy={}
  try: policy=json.load(open('owner_policy.json'))
  except: pass
  cap=int(policy.get('purchase_limit',policy.get('max_purchase',30000)))
  exempt=sum(1 for u in units if u.get('sku') in OLD)
  newn=len(units)-exempt; newcost=sum(float(u.get('cost',0)) for u in units if u.get('sku') not in OLD)
  out=[];spent=0
  for sku in skus:
   if sku not in cm: out.append({'sku':sku,'skip':'카탈로그 없음'});continue
   c=cm[sku]; own=[u for u in units if u.get('sku')==sku]; shelf=float(c.get('shelf_hours') or 999999); qty=min(2,LIMITS.get(sku,1)-len(own),18-newn)
   if qty<=0: out.append({'sku':sku,'skip':'신규 재고 한도 또는 SKU 한도'});continue
   if len(own)>=LIMITS.get(sku,1): out.append({'sku':sku,'skip':'SKU 한도'});continue
   if shelf<=48: out.append({'sku':sku,'skip':'단기 유통기한 품목 제외'});continue
   q=post('/api/supply',{'sku':sku,'qty':qty})
   if q.status_code!=402: out.append({'sku':sku,'status':q.status_code});continue
   z=q.json(); drawn=z.get('units',[]); total=z.get('total',0); grades=[str(x.get('grade','')).upper() for x in drawn]
   reason=None
   if total>cap or spent+total>100000:reason='매입 금액 한도'
   elif len(drawn)!=qty:reason='견적 수량 오류'
   elif sku!='G08f8a849' and 'C' in grades:reason='C 등급 제외'
   elif newcost+total>250000:reason='원가 합계 한도'
   else:
    lp=float(c.get('list_price',0)); competitors=sum(1 for s in shops if (s.get('stock') or {}).get(sku,0)>0)
    regular=competitors<=5
    expected=lp if regular else 0
    margin=expected*.99-420-total/qty
    if margin<1500:reason='예상 순이익 미달'
   if reason:out.append({'sku':sku,'skip':reason,'qty':qty,'total':total});continue
   p=z.get('pay',{});tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
   r=post('/api/supply',{'quote':z['quote'],'tx_hash':tx});out.append({'sku':sku,'status':r.status_code,'qty':qty,'total':total});
   if not r.is_success:break
   spent+=total;newn+=qty;newcost+=total
  json.dump({'results':out,'spent':spent},open('supply_audit.json','w'))
  return {'results':out,'spent':spent}
 except Exception as e:return {'error':str(e)}
