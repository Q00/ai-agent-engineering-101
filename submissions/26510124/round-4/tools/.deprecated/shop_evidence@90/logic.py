import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def run(args,kit):
    now=int(time.time()); base=kit.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); win=D(raw.get('restock'))
    # Only inventory's documented balance is accepted as credits; chain metadata is not a wallet balance.
    money={'credit_wei':N(ch.get('credit_wei'),True),'balance_wei':None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    if N(inv.get('balance')) is not None and money['credit_wei'] is not None: money['balance_wei']=N(inv.get('balance'))*money['credit_wei']
    errors += ["money.%s unavailable"%k for k,v in money.items() if v is None]
    fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    errors += ["fees.%s unavailable"%k for k,v in fees.items() if v is None]
    cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else D(cr).get('items',[]); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    if not catalog: errors.append('catalog invalid or empty')
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':None,'available':True,'supplied_at':None,'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    nxt=win.get('opens_at')
    if not isinstance(nxt,int) or nxt<=now: errors.append('next_supply_at unavailable or stale')
    rules={'storage_per_day_bps':None,'goods_hold_seconds':None}
    due={'storage_due_credits':None,'forum_due_credits':None}
    launch={'capital_credits':N(inv.get('start')),'acquired_units':None,'spent_credits':None}
    errors += ['rules.'+k+' unavailable' for k in rules]
    errors += [k+' unavailable' for k in due]
    errors += ['launch.'+k+' unavailable' for k,v in launch.items() if v is None]
    dm=raw.get('demand'); sig=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    for fn in ('evidence.json','observed.json'):(root/fn).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','errors':sorted(set(errors)),'units':len(units),'catalog':len(catalog),'observed_at':now}
