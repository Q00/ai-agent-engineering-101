import httpx,time,statistics,json,os

def run(args,kit):
 sku=str(args.get('sku','')); now=time.time()
 if not sku or len(sku)>32: return {'error':'invalid sku'}
 h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market
 def get(path):
  r=httpx.get(base+path,headers=h,timeout=30); r.raise_for_status(); return r.json()
 inv=get('/api/inventory'); units=inv.get('units',[])
 if len(units)>=40: return {'skip':'재고 40개 한도'}
 rows=[]; seq=0
 for i in range(100):
  z=get('/api/ledger?after='+str(seq)); batch=z if isinstance(z,list) else z.get('ledger',z.get('entries',z.get('events',[])))
  if not batch: break
  rows.extend(batch); new=max(int(x.get('seq',0)) for x in batch)
  if new<=seq: break
  seq=new
 sales=[x for x in rows if x.get('kind')=='settle' and x.get('ts',0)>=now-10800 and x.get('data',{}).get('sku')==sku and isinstance(x.get('data',{}).get('amount'),(int,float))]
 if not sales: return {'skip':'최근 3시간 정산 없음'}
 counts={}
 for x in rows:
  d=x.get('data',{})
  if x.get('kind')=='settle' and x.get('ts',0)>=now-3600 and d.get('shop','').rstrip('/')==kit.shop_url.rstrip('/') and d.get('sku')==sku: counts[sku]=counts.get(sku,0)+1
 own=[u for u in units if u.get('sku')==sku]; limit=5 if counts.get(sku,0)>=2 else 3
 if sku in ('G5c96ee78','G0d8316fb','G82c2dc86'): limit=min(limit,2)
 if len(own)>=limit: return {'skip':'SKU 재고 한도','count':len(own),'limit':limit}
 r=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=30)
 try: q=r.json()
 except: return {'error':'견적 응답 파싱 실패','status':r.status_code}
 if r.status_code!=402: return {'status':r.status_code,'body':q}
 audit={'time':now,'sku':sku,'storage':q.get('storage'),'fees':q.get('fees'),'total':q.get('total')}
 try:
  with open('supply_audit.json',encoding='utf8') as f: a=json.load(f)
 except: a=[]
 a.append(audit)
 with open('supply_audit.json','w',encoding='utf8') as f: json.dump(a[-100:],f,ensure_ascii=False)
 drawn=q.get('units',[])
 if not isinstance(drawn,list) or len(drawn)!=1: return {'skip':'견적 unit 확인 불가','quote':q}
 u=drawn[0]; grade=u.get('grade'); total=q.get('total')
 if grade not in ('A','B'): return {'skip':'C 또는 확인 불가 등급','audit':audit,'grade':grade}
 if not isinstance(total,(int,float)) or total<=0 or total>70000: return {'skip':'금액 한도 또는 확인 불가','audit':audit}
 same=[x['data']['amount'] for x in sales if x.get('data',{}).get('grade')==grade]
 if not same: return {'skip':'같은 등급 시세 없음','grade':grade,'audit':audit}
 median=statistics.median(same); ceiling=median*.99-510
 if total>=ceiling: return {'skip':'이익 기준 미달','median':median,'ceiling':ceiling,'audit':audit,'grade':grade}
 # 공급 기록에서 unit의 입고 시각을 확인할 수 없으면 오래된 동등 재고에 대해 보수적으로 매입을 중단한다.
 for old in own:
  if old.get('grade')!=grade: continue
  uid=old.get('unit'); found=[]
  for x in rows:
   if x.get('kind')!='supply': continue
   d=x.get('data',{}); s=json.dumps(d,ensure_ascii=False)
   if uid and uid in s: found.append(x.get('ts',0))
  if not found or max(found)<now-7200: return {'skip':'동급 기존 재고 입고 2시간 경과 또는 시각 미확인','audit':audit}
 p=q.get('pay',{})
 if not all(k in p for k in ('to','wei')) or not q.get('quote'): return {'skip':'결제 정보 확인 불가','audit':audit}
 tx=kit.pay(p['to'],int(p['wei']),p.get('data','0x'),role='shop')
 rr=httpx.post(base+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx},timeout=60)
 return {'status':rr.status_code,'body':rr.json(),'audit':audit,'median':median,'grade':grade}
