import time,httpx

def nap(wait,start):
    left=170-(time.monotonic()-start)
    if left>0: time.sleep(min(max(0,float(wait)),left))

def run(a,k):
    h={'authorization':'Bearer '+k.token('shop'),'content-type':'application/json'}
    total=0; out=[]; start=time.monotonic()
    for it in a.get('items',[]):
        if time.monotonic()-start>170: break
        sku=it['sku']; qty=int(it.get('qty',1))
        while True:
            r=httpx.post(k.market+'/api/supply',headers=h,json={'sku':sku,'qty':qty},timeout=25)
            if r.status_code!=429: break
            try: w=float(r.json().get('wait',1))
            except: w=1
            if 170-(time.monotonic()-start)<=0: break
            nap(w,start)
        try: q=r.json()
        except: q={}
        pay=q.get('pay',{}); cost=int(q.get('total',0) or 0)
        units=q.get('units')
        if isinstance(units,list) and units and all(isinstance(u,dict) and u.get('list_price') is not None and u.get('cost') is not None for u in units):
            unit_cost=sum(float(u['cost']) for u in units)
            list_total=sum(float(u['list_price']) for u in units)
            if unit_cost>list_total*0.58:
                out.append({'sku':sku,'qty':qty,'cost':cost,'status':'too_expensive','quote':q})
                continue
            if any(float(u.get('expires_at') or 9e9)-time.time()<72000 for u in units):
                out.append({'sku':sku,'qty':qty,'cost':cost,'status':'short_life'}); continue
            if any(str(u.get('grade')).upper()=='C' for u in units):
                out.append({'sku':sku,'qty':qty,'cost':cost,'status':'grade_c'}); continue
        if not pay or not q.get('quote') or total+cost>200000:
            out.append({'sku':sku,'status':'skipped','http_status':r.status_code,'quote':q}); continue
        tx=k.pay(pay['to'],int(pay['wei']),pay['data'],role='shop'); total+=cost
        while True:
            s=httpx.post(k.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx},timeout=25)
            if s.status_code!=429: break
            try: w=float(s.json().get('wait',1))
            except: w=1
            if 170-(time.monotonic()-start)<=0: break
            nap(w,start)
        try: z=s.json()
        except: z={'text':s.text}
        out.append({'sku':sku,'qty':qty,'cost':cost,'status':s.status_code,'tx_hash':tx,'result':z})
    return {'total':total,'results':out}
