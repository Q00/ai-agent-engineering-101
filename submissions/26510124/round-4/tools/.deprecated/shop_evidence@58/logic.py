import json,time,httpx
from pathlib import Path

def geti(o,k,positive=False):
    v=o.get(k) if isinstance(o,dict) else None
    if isinstance(v,bool) or not isinstance(v,int): return None
    return v if (v>0 if positive else v>=0) else None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
    local={}
    for fn in ('balance.json','state.json','intents.json','purchase_intents.json','refunds.json'):
        try: local[fn]=json.loads((p/fn).read_text())
        except Exception: local[fn]={}
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'local':local,'errors':errors},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{}); forum=raw.get('forum',{})
    if not isinstance(inv,dict): inv={}
    money={'credit_wei':geti(ch,'credit_wei',True),'balance_wei':None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    for obj in local.values():
        if isinstance(obj,dict):
            for key in ('balance_wei','gas_reserve_wei','pending_outgoing_wei'):
                if money[key] is None: money[key]=geti(obj,key)
    for key,val in money.items():
        if val is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':geti(ch,'market_fee_bps'),'seller_fixed':geti(ch,'network_fee_credits'),'buyer_bps':None,'buyer_fixed':None}
    for obj in local.values():
        if isinstance(obj,dict):
            if fees['buyer_bps'] is None: fees['buyer_bps']=geti(obj,'buyer_bps')
            if fees['buyer_fixed'] is None: fees['buyer_fixed']=geti(obj,'buyer_fixed')
    for key,val in fees.items():
        if val is None: errors.append('fees.'+key+' unavailable')
    cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else (cr.get('items',[]) if isinstance(cr,dict) else [])
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
    if not catalog: errors.append('catalog invalid or empty')
    units=inv.get('units') if isinstance(inv.get('units'),list) else []
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    units=[dict(x,id=x.get('id',x.get('unit'))) for x in units if isinstance(x,dict)]
    dem=raw.get('demand'); demand=dem if isinstance(dem,list) else (dem.get('signals',dem.get('events',[])) if isinstance(dem,dict) else [])
    if not isinstance(dem,(list,dict)): errors.append('demand invalid')
    nxt=geti(rest,'opens_at',True)
    if nxt is None or nxt<now: errors.append('next_supply_at unavailable or stale'); nxt=None
    def first(keys):
        for obj in (inv, inv.get('restock',{}) if isinstance(inv.get('restock'),dict) else {}, forum):
            for key in keys:
                v=geti(obj,key)
                if v is not None:return v
        return None
    storage=first(['storage_due_credits']); forum_due=first(['forum_due_credits']); sp=first(['storage_per_day_bps']); hold=first(['goods_hold_seconds'])
    for key,val in [('storage_due_credits',storage),('forum_due_credits',forum_due),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
        if val is None or (key.endswith('goods_hold_seconds') and val<1): errors.append(key+' unavailable')
    launch={'capital_credits':geti(inv,'start'),'acquired_units':None,'spent_credits':None}
    for obj in local.values():
        if isinstance(obj,dict):
            for key in ('acquired_units','spent_credits'):
                if launch[key] is None: launch[key]=geti(obj,key)
    for key,val in launch.items():
        if val is None: errors.append('launch.'+key+' unavailable')
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
