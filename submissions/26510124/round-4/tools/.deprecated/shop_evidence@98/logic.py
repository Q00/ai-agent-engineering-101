import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def run(args,kit):
    now=int(time.time()); base=kit.market; root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); errors=[]
    old={}
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: pass
    raw={}
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e: raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    chain=O(raw.get('chain')); inv=O(raw.get('inventory')); rest=O(raw.get('restock'))
    credit=I(chain.get('credit_wei'),True)
    balwei=None
    try:
        b=json.loads((root/'balance.json').read_text()); balwei=I(O(b).get('balance_wei'))
    except Exception: pass
    if balwei is None: errors.append('money.balance_wei unavailable')
    money={'credit_wei':credit,'balance_wei':balwei,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':I(chain.get('market_fee_bps')),'seller_fixed':I(chain.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for k,v in money.items():
        if v is None: errors.append('money.'+k+' unavailable')
    for k,v in fees.items():
        if v is None: errors.append('fees.'+k+' unavailable')
    cat={}; rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else O(rows).get('items',[])
    if isinstance(rows,list):
        for x in rows:
            if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    if not cat: errors.append('catalog invalid or empty')
    units=[]; rows=inv.get('units')
    if isinstance(rows,list):
        for x in rows:
            if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':None,'available':None,'supplied_at':None,'supply_grade':O(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    else: errors.append('inventory.units unavailable')
    opens=I(rest.get('opens_at')); next_supply_at=opens
    if opens is None or opens<=now: errors.append('next_supply_at unavailable or stale')
    launch=O(old.get('launch')); launch={'capital_credits':I(inv.get('start')) if inv.get('start') is not None else launch.get('capital_credits'),'acquired_units':I(launch.get('acquired_units')),'spent_credits':I(launch.get('spent_credits'))}
    for k,v in launch.items():
        if v is None: errors.append('launch.'+k+' unavailable')
    errors += ['money.gas_reserve_wei unavailable','money.pending_outgoing_wei unavailable','fees.buyer_bps unavailable','fees.buyer_fixed unavailable','storage_due_credits unavailable','forum_due_credits unavailable','rules.storage_per_day_bps unavailable','rules.goods_hold_seconds unavailable']
    d=raw.get('demand'); sig=d if isinstance(d,list) else O(d).get('signals',[])
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':None,'forum_due_credits':None,'rules':{'storage_per_day_bps':None,'goods_hold_seconds':None},'next_supply_at':next_supply_at,'catalog':cat,'units':units,'sales':old.get('sales',[]),'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    for fn in ('evidence.json','observed.json'): (root/fn).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(cat),'observed_at':now}
