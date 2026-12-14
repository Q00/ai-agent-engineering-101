import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def pick(*xs):
    for x in xs:
        if x is not None:return x
    return None
def run(args,kit):
    now=int(time.time()); base=kit.market; root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); errors=[]; raw={}
    try: old=json.loads((root/'evidence.json').read_text(encoding='utf-8'))
    except Exception: old={}
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e: raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    c=O(raw.get('chain')); inv=O(raw.get('inventory')); rest=O(raw.get('restock')); forum=raw.get('forum')
    try: b=O(json.loads((root/'balance.json').read_text(encoding='utf-8')))
    except Exception: b={}
    credit=I(pick(c.get('credit_wei'),O(c.get('chain')).get('credit_wei')),True)
    bal=I(pick(b.get('balance_wei'),O(b.get('wallet')).get('balance_wei')))
    money={'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':I(pick(b.get('gas_reserve_wei'),O(b.get('wallet')).get('gas_reserve_wei'))),'pending_outgoing_wei':I(pick(b.get('pending_outgoing_wei'),O(b.get('wallet')).get('pending_outgoing_wei')))}
    fees={'seller_bps':I(pick(c.get('market_fee_bps'),O(c.get('fees')).get('seller_bps'))),'seller_fixed':I(pick(c.get('network_fee_credits'),O(c.get('fees')).get('seller_fixed'))),'buyer_bps':I(O(c.get('fees')).get('buyer_bps')),'buyer_fixed':I(O(c.get('fees')).get('buyer_fixed'))}
    for k,v in {**money,**fees}.items():
        if v is None: errors.append(('money.' if k in money else 'fees.')+k+' unavailable')
    rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else O(rows).get('items',[]); cat={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    if not cat: errors.append('catalog invalid or empty')
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':O(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    rules=O(inv.get('rules')); rules.update({k:v for k,v in O(rest.get('rules')).items() if k not in rules})
    rr={'storage_per_day_bps':I(pick(rules.get('storage_per_day_bps'),rest.get('storage_per_day_bps'))),'goods_hold_seconds':I(pick(rules.get('goods_hold_seconds'),rest.get('goods_hold_seconds')),True)}
    due={'storage_due_credits':I(pick(inv.get('storage_due_credits'),rest.get('storage_due_credits'))),'forum_due_credits':I(pick(inv.get('forum_due_credits'),O(forum).get('due_credits')))}
    for k,v in {**rr,**due}.items():
        if v is None: errors.append(k+' unavailable')
    launch_old=O(old.get('launch')); launch={'capital_credits':I(pick(inv.get('start'),launch_old.get('capital_credits'))),'acquired_units':I(launch_old.get('acquired_units')),'spent_credits':I(launch_old.get('spent_credits'))}
    for k,v in launch.items():
        if v is None: errors.append('launch.'+k+' unavailable')
    opens=I(rest.get('opens_at')); next_supply_at=opens
    if opens is None or opens<=now: errors.append('next_supply_at unavailable or stale')
    d=raw.get('demand'); sig=d if isinstance(d,list) else O(d).get('signals',O(d).get('events',[]))
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rr,'next_supply_at':next_supply_at,'catalog':cat,'units':units,'sales':old.get('sales',[]),'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    for fn in ('evidence.json','observed.json'):(root/fn).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(cat),'observed_at':now}
