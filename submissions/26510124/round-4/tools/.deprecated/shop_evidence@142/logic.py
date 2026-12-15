import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    raw={}; errors=[]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=12); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+': '+str(e))
    limit=args.get('raw_chars',200000) if isinstance(args,dict) else 200000
    try: limit=max(1000,min(int(limit),1000000))
    except Exception: limit=200000
    raw_save=json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False)
    (root/'evidence_raw.json').write_text(raw_save[:limit],encoding='utf-8')
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock')); ir=D(inv.get('restock'))
    credit=I(ch.get('credit_wei'),True)
    bal=I(inv.get('balance'))
    money={'credit_wei':credit,'balance_wei':bal*credit if bal is not None and credit is not None else None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for p,g in [('money',money),('fees',fees)]:
        for k,v in g.items():
            if v is None: errors.append(p+'.'+k+' unavailable')
    cr=raw.get('catalog'); rows=A(cr) if isinstance(cr,list) else A(D(cr).get('items'))
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    for x in A(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            c=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':None,'available':None,'supplied_at':None,'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':I(ir.get('storage_per_day_bps') if 'storage_per_day_bps' in ir else rs.get('storage_per_day_bps')),'goods_hold_seconds':I(ir.get('goods_hold_seconds') if 'goods_hold_seconds' in ir else rs.get('goods_hold_seconds'),True)}
    due={'storage_due_credits':None,'forum_due_credits':None}; launch={'capital_credits':None,'acquired_units':None,'spent_credits':None}
    for g in (rules,due,launch):
        for k,v in g.items():
            if v is None: errors.append(k+' unavailable')
    nxt=rs.get('opens_at') if isinstance(rs.get('opens_at'),int) and rs.get('opens_at')>now else None
    if nxt is None: errors.append('next_supply_at unavailable or not future')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    dm=raw.get('demand'); sig=A(dm) if isinstance(dm,list) else A(D(dm).get('signals'))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
