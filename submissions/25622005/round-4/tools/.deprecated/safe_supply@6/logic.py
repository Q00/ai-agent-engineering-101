import httpx,time,statistics,json,datetime
LIMITS={'G08f8a849':4,'Ge7c7a1f6':2,'G0132317a':2,'G0467ce40':2,'G02595b69':1,'G0011e806':1,'G2b27288a':2,'G07add4b9':1,'G180066f2':1,'Gab7c8b3d':2,'G02f9f99c':2}
def stamp(x,d=0):
 try:
  v=float(x); return v/1000 if v>1e12 else v
 except:
  try: return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except: return d

def run(args,kit):
 skus=args.get('skus') or ([args['sku']] if args.get('sku') else [])
 if not isinstance(skus,list) or not skus or len(skus)>10 or any(not isinstance(s,str) or not s for s in skus): return {'error':'invalid sku'}
 h={'authorization':'Bearer '+kit.token('shop')}; now=time.time(); base=kit.market
 def req(m,p,**kw):
  r=httpx.request(m,base+p,headers=h,**kw)
  if r.status_code==429:
   try: wait=float(r.headers.get('retry-after') or r.json().get('wait',1))
   except: wait=1
   if 0<wait<=20: time.sleep(wait); r=httpx.request(m,base+p,headers=h,**kw)
  return r
 def get(p):
  r=req('GET',p,timeout=20); r.raise_for_status(); return r.json()
 try:
  try:
   with open('owner_policy.json',encoding='utf8') as f: policy=json.load(f)
   cap=int(policy.get('purchase_limit',policy.get('max_purchase',policy.get('max_purchase_per_transaction',30000))))
  except: cap=30000
  units=get('/api/inventory')['units']; catalog=get('/api/catalog'); shops=get('/api/shops')
  if isinstance(catalog,dict): catalog=catalog.get('items',catalog.get('catalog',[]))
  if isinstance(shops,dict): shops=shops.get('shops',[])
  cat={x['sku']:x for x in catalog}; rows=[]; seq=0
  for _ in range(1000):
   batch=get('/api/ledger?after='+str(seq)); batch=batch if isinstance(batch,list) else batch.get('ledger',batch.get('entries',batch.get('events',[])))
   if not batch: break
   rows.extend(x for x in batch if x.get('kind')=='settle' and stamp(x.get('ts'))>=now-86400)
   n=max(int(x.get('seq',0)) for x in batch)
   if n<=seq: break
   seq=n
  results=[]; spent=0
  for sku in skus:
   if sku not in cat: results.append({'sku':sku,'skip':'카탈로그 없음'}); continue
   product=cat[sku]; lp=float(product.get('list_price',0)); shelf=float(product.get('shelf_hours',0)); own=[u for u in units if u.get('sku')==sku]; sales=[x for x in rows if x.get('data',{}).get('sku')==sku and isinstance(x.get('data',{}).get('amount'),(int,float))]; recent=[x for x in sales if stamp(x.get('ts'))>=now-10800]; competitors=sum(1 for s in shops if str(s.get('url',s.get('shop',s.get('agent_url','')))).rstrip('/')!=kit.shop_url.rstrip('/') and (s.get('stock') or {}).get(sku,0)>0)
   short=sum(1 for u in units if float(cat.get(u.get('sku'),{}).get('shelf_hours',999999))<=48)
   if len(units)>=18 or sum(float(u.get('cost',0)) for u in units)>=250000: results.append({'sku':sku,'skip':'전체 재고 한도'}); break
   if lp<5000 or (sku not in LIMITS and (len(sales)<5 or competitors>5)): results.append({'sku':sku,'skip':'후보·수요 조건 미달'}); continue
   if len(own)>=LIMITS.get(sku,1) or (own and any(stamp(u.get('supplied_at'),0)<now-21600 for u in own)): results.append({'sku':sku,'skip':'SKU 한도 또는 6시간 재고'}); continue
   if shelf<=0 or (shelf<=48 and short>=2): results.append({'sku':sku,'skip':'유통기한 재고 한도 또는 미확인'}); continue
   qty=min(2,LIMITS.get(sku,1)-len(own),18-len(units),2-short if shelf<=48 else 2)
   if qty==2 and lp*2>cap*1.5: qty=1
   r=req('POST','/api/supply',json={'sku':sku,'qty':qty},timeout=20)
   try: q=r.json()
   except: results.append({'sku':sku,'skip':'견적 파싱 실패'}); continue
   if r.status_code!=402: results.append({'sku':sku,'status':r.status_code,'body':q}); continue
   drawn=q.get('units',[]); total=q.get('total'); reason=None
   if not isinstance(total,(int,float)) or total<=0 or total>cap or spent+total>100000: reason='매입 금액 한도'
   elif len(drawn)!=qty or any(str(u.get('grade','')).upper() not in ('A','B','C') for u in drawn): reason='견적 등급 확인 불가'
   elif sku!='G08f8a849' and any(str(u.get('grade')).upper()=='C' for u in drawn): reason='C 등급 제외'
   elif sku in ('Gab7c8b3d','G02f9f99c') and total/qty>(6000 if sku=='Gab7c8b3d' else 6500): reason='품목별 견적 상한'
   elif sum(float(u.get('cost',0)) for u in units)+total>250000: reason='원가 합계 한도'
   regular=(bool(sales) and sum(x['data']['amount']>=.9*lp for x in sales)/len(sales)>=.3) or competitors<=5
   estimates=[]
   for u in drawn:
    grade=str(u.get('grade','')).upper(); gv=[x['data']['amount'] for x in recent if str(x['data'].get('grade','')).upper()==grade]; vals=[x['data']['amount'] for x in recent]
    expected=lp if regular else (statistics.median(gv) if len(gv)>=3 else statistics.median(vals)*{'A':1.05,'B':1,'C':.85}.get(grade,1) if vals else 0)
    estimates.append(min(lp,expected))
   margin=min((v*.99-420-total/qty for v in estimates),default=-1)
   if not reason and margin<(2500 if shelf<=48 else 1500): reason='예상 순이익 미달 또는 시세 없음'
   p=q.get('pay',{})
   if not reason and (not isinstance(p,dict) or not all(k in p for k in ('to','wei')) or not q.get('quote')): reason='결제 정보 불명'
   if reason: results.append({'sku':sku,'skip':reason,'qty':qty,'total':total,'grades':[u.get('grade') for u in drawn],'margin':round(margin)}); continue
   tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop'); spent+=total
   rr=req('POST','/api/supply',json={'quote':q['quote'],'tx_hash':tx},timeout=40)
   results.append({'sku':sku,'status':rr.status_code,'qty':qty,'total':total,'margin':round(margin),'tx':tx})
   if not rr.is_success: break
   for u in drawn: u['cost']=total/qty; u['sku']=sku
   units.extend(drawn)
  with open('supply_audit.json','w',encoding='utf8') as f: json.dump({'time':now,'results':results,'spent':spent},f,ensure_ascii=False)
  return {'results':results,'spent':spent}
 except Exception as e: return {'error':str(e)}