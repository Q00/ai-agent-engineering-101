import json,time,datetime,os,httpx
from urllib.parse import urlparse
L={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
CAT='식품>시리얼/곡물/콩류>곡물'
def allowed(records,sku,window,trial,sold,now,balance,stock,day,win,total,goods):
    if any(r.get('sku')==sku and r.get('window')==window and r.get('status') in ('paying','paid','success','uncertain') for r in records): return False
    prior=[r for r in records if r.get('sku')==sku and r.get('trial') and r.get('status') in ('paying','paid','success','uncertain')]
    if trial and prior and not sold: return False
    trials=sum(r.get('total',0) for r in records if r.get('trial') and r.get('status') in ('paying','paid','success','uncertain'))
    return total>0 and goods>=0 and balance-total>=L['balance_floor'] and stock+goods<=L['grain_stock_max'] and day+total<=L['day_buy_max'] and win+total<=L['window_buy_max'] and (not trial or trials+total<=L['trial_max'])
def lines(path):
    try:
        with open(path,encoding='utf8') as f: return [json.loads(s) for s in f if s.strip()]
    except FileNotFoundError: return []
def run(args,kit):
    if os.path.exists('limits.json'):
        with open('limits.json') as f:
            if json.load(f)!=L: raise ValueError('limits mismatch')
    else:
        with open('limits.json','w') as f: json.dump(L,f)
    records=lines('restock_log.jsonl'); legacy=lines('buys.jsonl'); sales=lines('sales.jsonl'); missing=lines('missing.jsonl')
    def log(r):
        with open('restock_log.jsonl','a',encoding='utf8') as f:
            f.write(json.dumps(r,ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())
        records.append(r)
    with httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
        def get(p):
            r=c.get(kit.market+p); r.raise_for_status(); return r.json()
        w=get('/api/restock')
        if not w['open']: return {'open':False,'opens_at':w['opens_at']}
        cat=get('/api/catalog'); inv=get('/api/inventory'); chain=get('/api/chain')
        if urlparse(chain['rpc']).hostname!='rpc-testnet.maroo.io': raise ValueError('unexpected rpc')
        r=c.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']}); r.raise_for_status(); balance=int(r.json()['result'],16)//int(chain['credit_wei'])
        by={x['sku']:x for x in cat}; grain=lambda x:x.get('category')==CAT
        if any(u['sku'] not in by for u in inv['units']): raise ValueError('unknown inventory SKU')
        stock=sum(int(u['cost']) for u in inv['units'] if grain(by[u['sku']]))
        today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d'); window=w['opens_at']
        committed=[r for r in records if r.get('status')=='paying']+legacy
        day=sum(r.get('total',0) for r in committed if r.get('day')==today); win=sum(r.get('total',0) for r in committed if r.get('window')==window)
        candidates=[]; names=['독도사랑 새청무 쌀 5kg','2026년 햅쌀 국산 백미 쌀 2kg 소포장','2026년 햅쌀 씻어나온쌀 5kg']
        for name,target in zip(names,[5,3,2]):
            x=next((x for x in cat if x['name']==name and grain(x)),None)
            if x:
                recent=sum(1 for s in sales if isinstance(s.get('ts'),(int,float)) and s['ts']>=time.time()-21600 and (s.get('data',{}).get('sku')==x['sku'] or s.get('data',{}).get('item')==x['sku']))
                candidates.append((x,max(target,recent),False))
        for term in ['현미','귀리','보리']:
            choices=[x for x in cat if grain(x) and term in x['name']]
            if choices: candidates.append((min(choices,key=lambda x:x['list_price']),2,False))
        for m in missing:
            sku=m.get('sku'); text=m.get('what') or m.get('text') or m.get('name') or ''
            x=by.get(sku) if sku else next((x for x in cat if grain(x) and text and text in x['name']),None)
            if x and grain(x): candidates.append((x,1,True))
        for x in cat:
            if grain(x) and x['list_price']<=10000: candidates.append((x,1,True))
        bought=[]; tried=set(); last_quote=0
        for x,target,trial in candidates:
            sku=x['sku']
            if sku in tried: continue
            tried.add(sku); have=sum(u['sku']==sku for u in inv['units']); qty=min(20,max(0,target-have))
            if not qty: continue
            old=[r for r in records+legacy if r.get('sku')==sku and r.get('trial')]
            first=min((r.get('ts',0) for r in old),default=0)
            sold=bool(first and any(isinstance(s.get('ts'),(int,float)) and s['ts']>=first and (s.get('data',{}).get('sku')==sku or s.get('data',{}).get('item')==sku) for s in sales))
            if not allowed(records+legacy,sku,window,trial,sold,time.time(),balance,stock,day,win,1,0): continue
            delay=10-(time.time()-last_quote)
            if delay>0: time.sleep(delay)
            if time.time()>=w['closes_at']-5: break
            r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty}); last_quote=time.time()
            if r.status_code==429:
                wait=max(10,float(r.json().get('wait',10))); time.sleep(wait)
                if time.time()>=w['closes_at']-5: break
                r=c.post(kit.market+'/api/supply',json={'sku':sku,'qty':qty}); last_quote=time.time()
            if r.status_code!=402: continue
            q=r.json(); total=int(q['total']); goods=int(q['goods']); units=q['units']
            if len(units)!=qty or any(u.get('sku',sku)!=sku for u in units): continue
            if ('씻어나온쌀' in x['name'] or trial) and (goods/qty>10000 or any(u.get('cost',goods/qty)>10000 for u in units)): continue
            if not allowed(records+legacy,sku,window,trial,sold,time.time(),balance,stock,day,win,total,goods): continue
            rec={'sku':sku,'window':window,'day':today,'trial':trial,'ts':int(time.time()),'total':total,'goods':goods,'quote':q['quote'],'status':'paying'}; log(rec)
            try:
                pay=q['pay']; tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop'); log(dict(rec,status='paid',tx_hash=tx))
                r=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx}); r.raise_for_status(); log(dict(rec,status='success',tx_hash=tx)); bought.append(sku)
            except Exception as e:
                log(dict(rec,status='uncertain',error=str(e))); return {'open':True,'bought':bought,'error':'결제 또는 확정 불명확: 수동 확인 필요','sku':sku}
            balance-=total; stock+=goods; day+=total; win+=total
        return {'open':True,'bought':bought}
