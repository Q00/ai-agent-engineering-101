import httpx,time

def run(args,kit):
    items=args.get('items') or [{'sku':args.get('sku'),'qty':args.get('qty',1)}]
    budget=min(int(args.get('budget',1200000)),1200000); spent=0; out=[]; start=time.time()
    if not isinstance(items,list) or len(items)>25: return {'error':'items 최대 25개'}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}; base=kit.market.rstrip('/')
    with httpx.Client(timeout=25) as c:
        for it in items:
            if time.time()-start>155: break
            sku=it.get('sku'); qty=int(it.get('qty',1))
            if not sku or qty<1 or qty>20: out.append({'sku':sku,'error':'invalid'}); continue
            for attempt in range(3):
                r=c.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty}); q=r.json()
                if r.status_code==429:
                    time.sleep(min(float(q.get('wait',5))+0.3,15)); continue
                break
            if r.status_code!=402: out.append({'sku':sku,'status':r.status_code,'response':q}); continue
            total=int(q.get('total',0)); pay=q.get('pay') or {}
            if total<=0 or spent+total>budget: out.append({'sku':sku,'error':'budget','total':total}); continue
            tx=kit.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),role='shop'); spent+=total
            try:
                r2=c.post(base+'/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx}); out.append({'sku':sku,'status':r2.status_code,'paid':total,'tx':tx,'result':r2.json()})
            except Exception as e: out.append({'sku':sku,'paid':total,'tx':tx,'quote':q.get('quote'),'error':str(e)})
    return {'spent':spent,'items':out}
