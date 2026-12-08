import math,re,time
import httpx

def evaluate(q,spec,chain,gas,target,min_h,now,food_h=24,goods_h=48):
    us=q.get('units') or []
    if len(us)!=1 or us[0].get('sku')!=spec['sku'] or us[0].get('qty',1)!=1:
        return {'reason':'unexpected_units','recommended_qty':0}
    u=us[0]; g=u.get('grade'); total=int(q['total']); cost=int(u.get('cost',q.get('goods',total))); kind=u.get('kind'); expiry=u.get('expires_at'); hours=(float(expiry)-now)/3600 if expiry is not None else None
    if total<=0 or cost<=0 or (hours is not None and not math.isfinite(hours)): raise ValueError('invalid_quote')
    row={'grade':g,'cost':cost,'quote_total':total,'inherited_storage':q.get('storage'),'hours':round(hours,2) if hours is not None else None,'kind':kind,'recommended_qty':0}
    if kind not in ('food','goods'): return dict(row,reason='unknown_kind')
    market=spec['grades'].get(g)
    if not market: return dict(row,reason='no_same_grade_evidence')
    gross=int(market['price']); n=int(market['n']); obs=int(market['median']); hold=goods_h if kind=='goods' else food_h
    eff=gross*85//100 if hours is not None and hours<48 else gross
    storage=math.ceil(cost*hold/200)
    fee=eff*int(chain['market_fee_bps'])//10000+int(chain['network_fee_credits'])
    before=eff-fee-gas-total; net=before-storage; reasons=[]
    if n<2: reasons.append('thin_evidence')
    if net<target: reasons.append('insufficient_margin')
    if (hours is None and kind=='food') or (hours is not None and (hours<min_h or hours<=hold)): reasons.append('shelf_below_minimum')
    return dict(row,price=gross,effective_price=eff,median=obs,n=n,fee=fee,projected_storage=storage,assumed_hold_hours=hold,gas=gas,net_before_future_storage=before,net=net,reasons=reasons,recommended_qty=int(not reasons))

def run(args,kit):
    items=args['items']; gas=int(args.get('gas',500)); target=int(args.get('min_profit',500)); min_h=float(args.get('min_shelf_hours',36)); food_h=float(args.get('food_hold_hours',24)); goods_h=float(args.get('goods_hold_hours',48))
    if not isinstance(items,list) or not 1<=len(items)<=5 or gas<0 or target<0 or any(not math.isfinite(h) or not 0<=h<=720 for h in (min_h,food_h,goods_h)): raise ValueError('invalid_config')
    if len({s['sku'] for s in items})!=len(items): raise ValueError('duplicate_sku')
    for item in items:
        if not re.fullmatch(r'G[0-9a-fA-F]{8}',item['sku']) or not item['grades']: raise ValueError('invalid_item')
        for g,x in item['grades'].items():
            if g not in ('A','B','C') or not 0<int(x['price'])<=int(x['median']) or int(x['n'])<1: raise ValueError('invalid_grade_evidence')
    if kit.testing: return {'results':[],'dry_run':True}
    results=[]; last=0
    with httpx.Client(base_url=kit.market.rstrip('/'),timeout=6,follow_redirects=False) as c:
        def get(path,auth=None):
            r=c.get(path,headers=auth); r.raise_for_status(); return r.json()
        window=get('/api/restock')
        if not window.get('open'): return {'dry_run':True,'restock':window,'results':[]}
        auth={'authorization':'Bearer '+kit.token('shop')}
        chain=get('/api/chain'); units=get('/api/inventory',auth)['units']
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
                def quote():
                    nonlocal last
                    last=time.monotonic(); r=c.post('/api/supply',headers=auth,json={'sku':sku,'qty':1}); return r,r.json()
                r,q=quote()
                if r.status_code==429:
                    wait=max(10.6,float(q.get('wait',0))+0.5)
                    if wait<=11.6 and time.time()+wait+2<float(window['closes_at']):
                        time.sleep(wait); r,q=quote()
                if r.status_code!=402 or not q.get('quote'):
                    row.update(status=r.status_code,reason='no_quote',recommended_qty=0)
                else:
                    row.update(evaluate(q,item,chain,gas,target,min_h,time.time(),food_h,goods_h))
            except (httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError,OverflowError) as e:
                row.update(reason='quote_unverified',error=type(e).__name__,recommended_qty=0)
            results.append(row)
    return {'dry_run':True,'restock':window,'results':results}
