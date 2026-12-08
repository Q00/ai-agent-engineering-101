import time, math, re
import httpx

def evaluate(q, spec, chain, gas, target, min_h, now):
    us=q.get('units') or []
    if len(us)!=1 or us[0].get('sku')!=spec['sku'] or us[0].get('qty',1)!=1:
        return {'error':'unexpected_units','recommended_qty':0}
    u=us[0]; g=u.get('grade'); total=int(q['total']); cost=int(u.get('cost',q.get('goods',total))); expiry=u.get('expires_at'); hours=(float(expiry)-now)/3600 if expiry is not None else None
    row={'grade':g,'cost':cost,'quote_total':total,'inherited_storage':q.get('storage'),'hours':round(hours,2) if hours is not None else None,'kind':u.get('kind'),'recommended_qty':0}
    market=spec['grades'].get(g)
    if not market:
        return dict(row,reason='no_same_grade_evidence')
    gross=int(market['price']); n=int(market['n']); obs=int(market['median']); goods=u.get('kind')=='goods'
    eff=gross*85//100 if hours is not None and hours<48 else gross
    storage=(24*cost+99)//100 if goods else 0
    fee=eff*int(chain['market_fee_bps'])//10000+int(chain['network_fee_credits'])
    net=eff-fee-storage-gas-total
    reasons=[]
    if n<2: reasons.append('thin_evidence')
    if net<target: reasons.append('insufficient_margin')
    if not goods and (hours is None or not math.isfinite(hours) or hours<min_h): reasons.append('shelf_below_minimum')
    return dict(row,price=gross,effective_price=eff,median=obs,n=n,fee=fee,projected_storage=storage,gas=gas,net=net,reasons=reasons,recommended_qty=0 if reasons else 1)

def run(args,kit):
    items=args['items']; gas=int(args.get('gas',200)); target=int(args.get('min_profit',500)); min_h=float(args.get('min_shelf_hours',36))
    if not isinstance(items,list) or not 1<=len(items)<=5 or gas<0 or target<0 or not math.isfinite(min_h) or min_h<0: raise ValueError('invalid_config')
    if len({s['sku'] for s in items})!=len(items): raise ValueError('duplicate_sku')
    for item in items:
        if not re.fullmatch(r'G[0-9a-fA-F]{8}',item['sku']) or not item['grades']: raise ValueError('invalid_item')
        for g,x in item['grades'].items():
            if g not in ('A','B','C') or not 0<int(x['price'])<=int(x['median']) or int(x['n'])<1: raise ValueError('invalid_grade_evidence')
    if kit.testing: return {'results':[],'dry_run':True}
    base=kit.market.rstrip('/'); results=[]; last=0
    with httpx.Client(base_url=base,timeout=6,follow_redirects=False) as c:
        def get(path,auth=None):
            r=c.get(path,headers=auth); r.raise_for_status(); return r.json()
        window=get('/api/restock')
        if not window.get('open'): return {'dry_run':True,'restock':window,'results':[]}
        auth={'authorization':'Bearer '+kit.token('shop')}
        chain=get('/api/chain'); inv=get('/api/inventory',auth); units=inv['units']
        if not isinstance(units,list) or any(not u.get('sku') for u in units): raise ValueError('invalid_inventory')
        owned={u['sku'] for u in units}
        for item in items:
            sku=item['sku']; row={'sku':sku}
            if sku in owned:
                results.append(dict(row,reason='already_owned',recommended_qty=0)); continue
            delay=max(0,last+10.6-time.monotonic()) if last else 0
            if time.time()+delay+2>=float(window['closes_at']):
                results.append(dict(row,reason='window_closing',recommended_qty=0)); continue
            if delay: time.sleep(delay)
            try:
                last=time.monotonic(); r=c.post('/api/supply',headers=auth,json={'sku':sku,'qty':1}); q=r.json()
                if r.status_code==429:
                    wait=max(0,float(q.get('wait',0)))
                    if wait<=11 and time.time()+max(10.6,wait+0.5)+2<float(window['closes_at']):
                        time.sleep(max(10.6,wait+0.5)); last=time.monotonic(); r=c.post('/api/supply',headers=auth,json={'sku':sku,'qty':1}); q=r.json()
                if r.status_code!=402 or not q.get('quote'):
                    row.update(status=r.status_code,reason='no_quote',recommended_qty=0)
                else:
                    row.update(evaluate(q,item,chain,gas,target,min_h,time.time()))
            except (httpx.HTTPError,ValueError,KeyError,TypeError) as e:
                row.update(reason='quote_unverified',error=type(e).__name__,recommended_qty=0)
            results.append(row)
    return {'dry_run':True,'restock':window,'results':results}
