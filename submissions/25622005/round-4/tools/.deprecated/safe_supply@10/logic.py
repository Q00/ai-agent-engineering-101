import httpx,time,json
LIMIT={'G08f8a849':4,'Ge7c7a1f6':2,'G0132317a':2,'G0467ce40':2,'G02595b69':1,'G0011e806':1,'G2b27288a':2,'G07add4b9':1,'G180066f2':1,'Gab7c8b3d':2,'G02f9f99c2':2}
OLD={'G159be1f8','G010b96aa','G00c60e91','Gd0204ca5'}
def run(args,kit):
 skus=args.get('skus',[])
 if not isinstance(skus,list) or not skus:return {'error':'invalid sku'}
 base=kit.market; h={'authorization':'Bearer '+kit.token('shop')}
 def get(p):
  r=httpx.get(base+p,headers=h,timeout=30); r.raise_for_status(); return r.json()
 def quote(s,q):
  for _ in range(4):
   r=httpx.post(base+'/api/supply',headers=h,json={'sku':s,'qty':q},timeout=40)
   if r.status_code!=429:return r
   try:w=float(r.json().get('wait',r.headers.get('retry-after',10)))
   except:w=10
   time.sleep(min(120,max(1,w)))
  return r
 try:
  units=get('/api/inventory').get('units',[]); cc=get('/api/catalog'); ss=get('/api/shops')
  cc=cc.get('items',cc.get('catalog',[])) if isinstance(cc,dict) else cc; ss=ss.get('shops',[]) if isinstance(ss,dict) else ss; cm={x['sku']:x for x in cc}
  try: pol=json.load(open('owner_policy.json',encoding='utf8'))
  except: pol={}
  cap=int(pol.get('purchase_limit',pol.get('max_purchase',30000)))
  fresh=[u for u in units if u.get('sku') not in OLD]; n=len(fresh); cost=sum(float(u.get('cost',0)) for u in fresh); short=sum(float(cm.get(u.get('sku'),{}).get('shelf_hours',999999))<=48 for u in fresh)
  out=[]; spent=0
  for sku in skus:
   if sku not in cm: out.append({'sku':sku,'skip':'카탈로그 없음'}); continue
   c=cm[sku]; shelf=float(c.get('shelf_hours') or 999999); own=sum(u.get('sku')==sku for u in units); q=min(2,max(0,LIMIT.get(sku,1)-own),max(0,18-n))
   if shelf<=48:q=min(q,max(0,2-short))
   if q<=0:out.append({'sku':sku,'skip':'재고 한도 또는 SKU 한도'});continue
   r=quote(sku,q)
   if r.status_code!=402:out.append({'sku':sku,'status':r.status_code});continue
   z=r.json(); us=z.get('units',[]); total=int(z.get('total',0)); grades=[str(u.get('grade','')).upper() for u in us]; margin=float(c.get('list_price',0))*.99-420-total/q
   reason=None
   if len(us)!=q:reason='견적 수량 오류'
   elif total>cap or spent+total>100000:reason='매입 금액 한도'
   elif sku!='G08f8a849' and 'C' in grades:reason='C 등급 제외'
   elif n+q>18 or cost+total>250000:reason='신규 재고 한도'
   elif margin<(2500 if shelf<=48 else 1500):reason='예상 순이익 미달'
   if reason:out.append({'sku':sku,'skip':reason,'qty':q,'total':total});continue
   p=z.get('pay',{}); tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop'); d=httpx.post(base+'/api/supply',headers=h,json={'quote':z['quote'],'tx_hash':tx},timeout=40); out.append({'sku':sku,'status':d.status_code,'qty':q,'total':total})
   if not d.is_success:break
   spent+=total;n+=q;cost+=total;short+=q if shelf<=48 else 0
  json.dump({'results':out,'spent':spent},open('supply_audit.json','w'),ensure_ascii=False);return {'results':out,'spent':spent}
 except Exception as e:return {'error':str(e)}