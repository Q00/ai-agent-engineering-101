import json,math,re,time,os,fcntl
import httpx

def req(base,path,token=None,body=None):
    r=httpx.request('POST' if body is not None else 'GET',base+path,headers={'authorization':'Bearer '+token} if token else {},json=body,timeout=18,follow_redirects=False)
    return r.status_code,r.json()

def integer(x,lo=0,hi=10**12):
    if type(x) is bool or not re.fullmatch(r'[0-9]+',str(x)): raise ValueError('invalid_integer')
    n=int(x)
    if not lo<=n<=hi: raise ValueError('integer_out_of_range')
    return n

def fees_from(chain):
    return dict(bps=integer(chain['market_fee_bps'],0,9999),network=integer(chain['network_fee_credits']))

def quote_summary(q,now):
    units=q.get('units'); rows=[]
    for u in (units[:20] if isinstance(units,list) else []):
        if not isinstance(u,dict): continue
        rem=None
        try:
            h=(float(u['expires_at'])-now)/3600
            if math.isfinite(h): rem=round(h,2)
        except (KeyError,TypeError,ValueError,OverflowError): pass
        rows.append(dict(sku=u.get('sku'),grade=u.get('grade'),qty=u.get('qty',1),remaining_shelf_hours=rem))
    return dict(total=q.get('total'),units=rows)

def plan(q,a,now):
    total=integer(q['total'],1)
    if total>a['max_total']: raise ValueError('quote_above_cap')
    units=q.get('units')
    if not isinstance(units,list) or not units: raise ValueError('missing_quote_units')
    rev=fees=count=0;rows=[];ids=set()
    for u in units:
        g=u.get('grade')
        if u.get('sku')!=a['sku'] or g not in ('A','B','C') or (a['grade'] and g!=a['grade']): raise ValueError('quote_sku_or_grade_mismatch')
        n=integer(u.get('qty',1),1,20);count+=n
        uid=u.get('unit')
        if uid:
            if uid in ids or n!=1: raise ValueError('duplicate_or_grouped_unit')
            ids.add(uid)
        expiry=u.get('expires_at');storage=a['storage']
        if expiry is None:
            if u.get('kind')!='goods': raise ValueError('expiry_unverified')
            storage=max(storage,(24*integer(u.get('cost',total),1)+99)//100);rem=None
        else:
            rem=(float(expiry)-now)/3600
            if not math.isfinite(rem) or rem<=0 or rem<a['min_shelf']: raise ValueError('short_shelf')
        if g not in a['prices'] and 'default' not in a['prices']: raise ValueError('sale_price_missing_for_quote_grade')
        price=integer(a['prices'].get(g,a['prices'].get('default')),1)
        eff=price*85//100 if rem is not None and rem<a['urgency'] else price
        rev+=eff*n;fees+=(eff*a['bps']//10000+a['network']+storage)*n
        rows.append(dict(unit=uid,grade=g,qty=n,list=price,eff=eff,rem_h=None if rem is None else round(rem,2)))
    if count!=a['qty']: raise ValueError('quote_quantity_mismatch')
    fees+=a['gas'];profit=rev-fees-total;needed=count*a['min_profit']
    return dict(qty=count,goods=total,quote_goods=q.get('goods'),quote_storage=q.get('storage'),revenue=rev,fees=fees,gas=a['gas'],profit=profit,needed=needed,units=rows,**{'pass':profit>=needed})

def inventory(iv,a):
    units=iv.get('units')
    if not isinstance(units,list) or any(not isinstance(u,dict) or not u.get('sku') or not u.get('unit') for u in units) or len({u['unit'] for u in units})!=len(units): raise ValueError('inventory_unverified')
    c=len(units);s=sum(u['sku']==a['sku'] for u in units);n=a['qty']
    return dict(current=c,after=c+n,sku_current=s,sku_after=s+n,max=a['max_units'],sku_max=a['max_sku_units'],over=c+n>a['max_units'] or s+n>a['max_sku_units'])

def add_log(path,entry):
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,'a',encoding='utf-8') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        f.write(json.dumps(entry,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())

def run(args,kit):
    ex=args.get('execute') is True;snap=args.get('quote_snapshot');out={'ok':False,'dry_run':not ex}
    try:
        sku=str(args.get('sku',''));grade=str(args.get('grade') or '').upper();qty=integer(args.get('qty',1),1,20)
        out.update(sku=sku,qty=qty)
        if not sku or grade not in ('','A','B','C'): raise ValueError('invalid_sku_or_grade')
        if ex and snap is not None: raise ValueError('snapshot_execution_forbidden')
        if ex and (not grade or 'max_total' not in args): raise ValueError('execution_requires_grade_and_max_total')
        prices=args.get('sale_prices') or ({grade or 'default':args['sale_price']} if 'sale_price' in args else {})
        if not isinstance(prices,dict): raise ValueError('invalid_sale_prices')
        a=dict(sku=sku,grade=grade,qty=qty,prices=prices,max_total=integer(args.get('max_total',30000 if ex else 10**9),1,30000 if ex else 10**9),min_profit=integer(args.get('min_profit',500)),min_shelf=float(args.get('min_shelf_hours',24)),urgency=float(args.get('urgency_hours',48)),storage=integer(args.get('storage_cost_per_unit',60)),gas=integer(args.get('gas_cost',200)),max_units=integer(args.get('max_units',20),1),max_sku_units=integer(args.get('max_sku_units',20),1))
        if not all(math.isfinite(k) and k>=0 for k in (a['min_shelf'],a['urgency'])): raise ValueError('invalid_shelf_policy')
        if snap is not None:
            sc=snap.get('chain');a.update(fees_from(sc) if sc is not None else dict(bps=100,network=420));out['fee_source']='snapshot' if sc is not None else 'estimate'
            now=float(snap.get('now',time.time()));out['quote_summary']=quote_summary(snap,now)
            p=plan(snap,a,now);out['plan']=p
            if 'inventory' in snap: out['inventory']=inventory(snap['inventory'],a)
            out['ok']=p['pass'] and not out.get('inventory',{}).get('over',False)
            return out
        if kit.testing: raise ValueError('network_disabled_in_test')
        base=kit.market.rstrip('/');token=kit.token('shop')
        status,iv=req(base,'/api/inventory',token)
        if status!=200: raise ValueError('inventory_unverified')
        out['inventory']=inventory(iv,a)
        if out['inventory']['over']: raise ValueError('inventory_limit')
        status,rs=req(base,'/api/restock')
        if status!=200 or rs.get('open') is not True:
            out['restock']=rs;raise ValueError('supply_closed')
        status,chain=req(base,'/api/chain')
        if status!=200: raise ValueError('chain_unverified')
        a.update(fees_from(chain));out['fee_source']='official_chain';out['fee_rates']=fees_from(chain)
        status,q=req(base,'/api/supply',token,{'sku':sku,'qty':qty})
        if status!=402 or not q.get('quote') or not isinstance(q.get('pay'),dict):
            out.update(status=status,quote_error=q);raise ValueError('no_quote')
        now=time.time();out['quote_id']=q['quote'];out['quote_summary']=quote_summary(q,now)
        p=plan(q,a,now);out['plan']=p
        if not p['pass']: raise ValueError('insufficient_margin')
        if not ex:
            out['ok']=True;return out
        status,iv=req(base,'/api/inventory',token)
        if status!=200: raise ValueError('inventory_unverified')
        out['inventory']=inventory(iv,a)
        if out['inventory']['over']: raise ValueError('inventory_limit')
        total=p['goods'];pay=q['pay'];to=pay['to'];data=pay['data'];wei=integer(pay['wei'],1,10**35)
        if not isinstance(to,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or to.lower()!=str(chain['market_address']).lower() or wei!=total*integer(chain['credit_wei'],1,10**30) or not isinstance(data,str) or not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',data): raise ValueError('payment_mismatch')
        if integer(iv['balance'])<total+a['gas']: raise ValueError('insufficient_balance')
        entry=dict(ts=int(time.time()),sku=sku,qty=qty,total=total,quote=q['quote']);path='data/purchases.jsonl'
        add_log(path,dict(entry,stage='payment_intent'));out['payment_attempted']=True
        tx=kit.pay(to,wei,data,'shop');out['tx_hash']=tx
        add_log(path,dict(entry,tx=tx,stage='payment_sent'))
        status,cf=req(base,'/api/supply',token,{'quote':q['quote'],'tx_hash':tx});out.update(confirm_status=status,confirm=cf)
        confirmed=cf.get('units') if isinstance(cf,dict) else None
        if status!=200 or not isinstance(confirmed,list) or len(confirmed)!=qty or any(not u.get('unit') or u.get('sku')!=sku for u in confirmed) or len({u['unit'] for u in confirmed})!=qty: raise ValueError('confirmation_unverified')
        out['units']=[u['unit'] for u in confirmed]
        add_log(path,dict(entry,tx=tx,stage='confirmed',units=out['units']));out['ok']=True
    except Exception as e:
        out['error']=str(e)
        if out.get('payment_attempted'): out['reconcile_before_retry']=True
    return out
