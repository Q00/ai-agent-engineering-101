import httpx,time,json
LIMIT={'G08f8a849':4,'Ge7c7a1f6':2,'G0132317a':2,'G0467ce40':2,'G02595b69':1,'G0011e806':1,'G2b27288a':2,'G07add4b9':1,'G180066f2':1,'Gab7c8b3d':2,'G02f9f99c2':2}
LEGACY_BEFORE=1795618806
def num(x,d=0.0):
 try:return float(x) if x is not None else d
 except:return d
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
   try:w=num(r.json().get('wait'),10)
   except:w=10
   time.sleep(min(120,max(1,w)))
  return r
 try:
  units=get('/api/inventory').get('units',[]); raw=get('/api/catalog'); cat=raw.get('items',raw.get('catalog',[])) if isinstance(raw,dict) else raw; cm={x.get('sku'):x for x in cat if isinstance(x,dict)}
  try: pol=json.load(open('owner_policy.json',encoding='utf8'))
  except: pol={}
  if isinstance(pol,list):
   vals=[x for x in pol if isinstance(x,dict) and ('purchase_limit' in x or 'max_purchase' in x)]
   pol=vals[-1] if vals else {}
  cap=int(num(pol.get('purchase_limit',pol.get('max_purchase',30000)),30000)); fresh=[u for u in units if num(u.get('supplied_at'))>=LEGACY_BEFORE]; n=len(fresh); cost=sum(num(u.get('cost')) for u in fresh); short=sum(num(cm.get(u.get('sku'),{}).get('shelf_hours'),999999)<=48 for u in fresh); out=[]; spent=0
  for sku in skus:
   if sku not in cm: out.append({'sku':sku,'skip':'카탈로그 없음'}); continue
   c=cm[sku]; shelf=num(c.get('shelf_hours'),999999); own=sum(u.get('sku')==sku and num(u.get('supplied_at'))>=LEGACY_BEFORE for u in units); q=min(2,max(0,LIMIT.get(sku,1)-own),max(0,18-n))
   if shelf<=48:q=min(q,max(0,2-short))
   if q<=0:out.append({'sku':sku,'skip':'재고 한도 또는 SKU 한도'});continue
   r=quote(sku,q)
   if r.status_code!=402:out.append({'sku':sku,'status':r.status_code});continue
   z=r.json(); us=z.get('units') or []; total=int(num(z.get('total'))); grades=[str(u.get('grade','')).upper() for u in us]; margin=num(c.get('list_price'))*.99-420-(total/q if q else 0); reason=None
   if len(us)!=q:reason='견적 수량 오류'
   elif total>cap or spent+total>100000:reason='매입 금액 한도'
   elif sku!='G08f8a849' and 'C' in grades:reason='C 등급 제외'
   elif n+q>18 or cost+total>250000:reason='신규 재고 한도'
   elif margin<(2500 if shelf<=48 else 1500):reason='예상 순이익 미달'
   if reason:out.append({'sku':sku,'skip':reason,'qty':q,'total':total});continue
   p=z.get('pay') or {}; tx=kit.pay(p['to'],int(num(p.get('wei'))),p.get('data','0x'),role='shop'); d=httpx.post(base+'/api/supply',headers=h,json={'quote':z.get('quote'),'tx_hash':tx},timeout=40); out.append({'sku':sku,'status':d.status_code,'qty':q,'total':total})
   if not d.is_success:break
   spent+=total;n+=q;cost+=total
   if shelf<=48:short+=q
  json.dump({'results':out,'spent':spent},open('supply_audit.json','w'),ensure_ascii=False); return {'results':out,'spent':spent}
 except Exception as e:return {'error':str(e)}