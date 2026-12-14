def market(kit,now):   # market settle prices of the last 12 h per SKU, cached in customers/_market.json (refreshed every 10 min)
    try: m=json.load(open('customers/_market.json'))
    except Exception: m={'ts':0,'seq':0,'rows':[]}
    if now-m.get('ts',0)>600:
        try:
            a=m.get('seq',0); rows=[r for r in m.get('rows',[]) if r[0]>now-12*3600]
            for _ in range(40):
                x=httpx.get(kit.market+'/api/ledger',params={'after':a},timeout=10).json()
                for e in x:
                    d=e.get('data') or {}
                    if e.get('kind')=='settle' and d.get('amount') and d.get('sku') and e['ts']>now-12*3600: rows.append([e['ts'],d['sku'],d['amount']])
                if x: a=x[-1]['seq']
                if len(x)<500: break
            m={'ts':now,'seq':a,'rows':rows}
            try: os.makedirs('customers',exist_ok=True); json.dump(m,open('customers/_market.json','w'))
            except Exception: pass
        except Exception: pass
    by={}
    for t,s,v in m.get('rows',[]): by.setdefault(s,[]).append(v)
    return {s:(sorted(v)[len(v)//2],len(v)) for s,v in by.items()}
