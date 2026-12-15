import json,time,httpx,os,datetime
from urllib.parse import urlparse

def run(args,kit):
    limits={'balance_floor':2500000,'grain_stock_max':600000,'day_buy_max':400000,'window_buy_max':150000,'trial_max':200000}
    if os.path.exists('limits.json'):
        with open('limits.json') as f:
            if json.load(f)!=limits: raise ValueError('limits mismatch')
    else:
        with open('limits.json','w') as f: json.dump(limits,f)
    with httpx.Client(timeout=20,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
        def get(p):
            r=c.get(kit.market+p); r.raise_for_status(); return r.json()
        window=get('/api/restock')
        if not window['open']: return {'open':False,'opens_at':window['opens_at']}
        cat=get('/api/catalog'); inv=get('/api/inventory'); chain=get('/api/chain')
        if urlparse(chain['rpc']).hostname!='rpc-testnet.maroo.io': raise ValueError('unexpected RPC host')
        rr=c.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']}); rr.raise_for_status(); balance=int(rr.json()['result'],16)//int(chain['credit_wei'])
        bysku={x['sku']:x for x in cat}; grain=lambda x:x.get('category')=='식품>시리얼/곡물/콩류>곡물'
        stock=sum(u['cost'] for u in inv['units'] if grain(bysku.get(u['sku'],{})))
        today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d'); day=win=trial=0
        if os.path.exists('buys.jsonl'):
            with open('buys.jsonl',encoding='utf8') as f:
                for line in f:
                    b=json.loads(line); day+=b['total'] if b['day']==today else 0; win+=b['total'] if b['window']==window['opens_at'] else 0; trial+=b['total'] if b.get('trial') else 0
        names=['독도사랑 새청무 쌀 5kg','2026년 햅쌀 국산 백미 쌀 2kg 소포장','2026년 햅쌀 씻어나온쌀 5kg']; targets=[5,3,2]; candidates=[]
        for n,t in zip(names,targets):
            for x in cat:
                if x['name']==n and grain(x): candidates.append((x,t,False)); break
        for term in ['현미','귀리','보리']:
            choices=[x for x in cat if grain(x) and term in x['name']]
            if choices: candidates.append((min(choices,key=lambda x:x['list_price']),2,False))
        for x in cat:
            if grain(x) and x['list_price']<=10000 and x['sku'] not in {a[0]['sku'] for a in candidates}: candidates.append((x,1,True))
        bought=[]
        for x,target,is_trial in candidates:
            have=sum(1 for u in inv['units'] if u['sku']==x['sku']); qty=max(0,min(20,target-have))
            if not qty or is_trial and trial>=limits['trial_max']: continue
            r=c.post(kit.market+'/api/supply',json={'sku':x['sku'],'qty':qty})
            if r.status_code==429:
                wait=float(r.json().get('wait',10)); time.sleep(min(wait+1,15)); r=c.post(kit.market+'/api/supply',json={'sku':x['sku'],'qty':qty})
            if r.status_code!=402: continue
            q=r.json(); total=int(q['total']); goods=int(q.get('goods',total)); units=q.get('units',[])
            if not units or any(u.get('sku',x['sku'])!=x['sku'] for u in units): continue
            if '씻어나온쌀' in x['name'] and (goods/qty>10000 or any(u.get('cost',goods/qty)>10000 for u in units)): continue
            if is_trial and (goods/qty>10000 or trial+total>limits['trial_max']): continue
            if balance-total<limits['balance_floor'] or stock+goods>limits['grain_stock_max'] or day+total>limits['day_buy_max'] or win+total>limits['window_buy_max']: continue
            pay=q['pay']; tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop'); r=c.post(kit.market+'/api/supply',json={'quote':q['quote'],'tx_hash':tx}); r.raise_for_status()
            rec={'day':today,'window':window['opens_at'],'sku':x['sku'],'total':total,'trial':is_trial,'ts':int(time.time()),'tx_hash':tx}
            with open('buys.jsonl','a',encoding='utf8') as f: f.write(json.dumps(rec)+'\n')
            bought.append(rec); balance-=total; day+=total; win+=total; stock+=goods; trial+=total if is_trial else 0; time.sleep(10)
        return {'open':True,'bought':bought}
