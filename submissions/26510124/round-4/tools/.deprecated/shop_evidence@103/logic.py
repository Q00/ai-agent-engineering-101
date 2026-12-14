import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def I(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def find(x,keys):
    if isinstance(x,dict):
        for k in keys:
            if k in x and I(x[k]) is not None:return I(x[k])
        for v in x.values():
            z=find(v,keys)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,keys)
            if z is not None:return z
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);base=kit.market;raw={};errs=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
            r=httpx.get(base+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)};errs.append(n+' unavailable')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    try:
        b=O(json.loads((root/'balance.json').read_text()));b=O(b.get('result',b))
    except Exception:b={}
    ch=O(raw.get('chain')); inv=O(raw.get('inventory')); rest=O(raw.get('restock')); forum=raw.get('forum')
    money={'credit_wei':I(ch.get('credit_wei'),True),'balance_wei':I(b.get('balance_wei')),'gas_reserve_wei':find(b,['gas_reserve_wei']), 'pending_outgoing_wei':find(b,['pending_outgoing_wei'])}
    fees={'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':find(ch,['buyer_bps','buyer_fee_bps']),'buyer_fixed':find(ch,['buyer_fixed','buyer_fee_credits'])}
    for g,d in [('money',money),('fees',fees)]:
        for k,v in d.items():
            if v is None:errs.append(g+'.'+k+' unavailable')
    rows=raw.get('catalog');rows=rows if isinstance(rows,list) else O(rows).get('items',[]);cat={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None:
            c=O(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list):errs.append('inventory.units unavailable')
    rules={'storage_per_day_bps':find(inv,['storage_per_day_bps']) or find(rest,['storage_per_day_bps']),'goods_hold_seconds':find(inv,['goods_hold_seconds']) or find(rest,['goods_hold_seconds'])}
    for k,v in rules.items():
        if v is None:errs.append('rules.'+k+' unavailable')
    sd=find(inv,['storage_due_credits','storage_due']);fd=find(inv,['forum_due_credits','forum_due'])
    if sd is None:sd=find(rest,['storage_due_credits','storage_due'])
    if fd is None:fd=find(forum,['forum_due_credits','forum_due'])
    if sd is None:errs.append('storage_due_credits unavailable')
    if fd is None:errs.append('forum_due_credits unavailable')
    prev=O(old.get('launch'));launch={'capital_credits':find(inv,['start','capital_credits']) if find(inv,['start','capital_credits']) is not None else I(prev.get('capital_credits')),'acquired_units':find(inv,['acquired_units']) if find(inv,['acquired_units']) is not None else I(prev.get('acquired_units')),'spent_credits':find(inv,['spent_credits']) if find(inv,['spent_credits']) is not None else I(prev.get('spent_credits'))}
    for k,v in launch.items():
        if v is None:errs.append('launch.'+k+' unavailable')
    nxt=find(rest,['opens_at']);
    if nxt is None or nxt<=now:errs.append('next_supply_at unavailable or stale')
    d=raw.get('demand');sig=d if isinstance(d,list) else O(d).get('signals',O(d).get('events',[]))
    e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':sd,'forum_due_credits':fd,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales',[]),list) else [],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat),'observed_at':now}