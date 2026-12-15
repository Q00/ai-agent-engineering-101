import json,time,httpx
from pathlib import Path

def load(p):
    try:return json.loads(Path(p).read_text())
    except Exception:return {}
def nonneg(x):
    return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def pos(x):
    return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None
def pick(*xs):
    for x in xs:
        if x is not None:return x
    return None
def run(args,kit):
    now=int(time.time()); base=kit.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for n,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
        except Exception as e:
            raw[n]={'error':type(e).__name__+': '+str(e)}; errors.append(n+' unavailable')
    d=Path('state/shop'); d.mkdir(parents=True,exist_ok=True)
    (d/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    oldb=load(d/'balance.json'); olds=load(d/'state.json')
    cw=pos(ch.get('credit_wei')); bal=nonneg(inv.get('balance'))
    bw=nonneg(oldb.get('balance_wei'))
    if bw is None and cw is not None and bal is not None:bw=bal*cw
    money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':nonneg(oldb.get('gas_reserve_wei')),'pending_outgoing_wei':nonneg(oldb.get('pending_outgoing_wei'))}
    fees={'seller_bps':nonneg(ch.get('market_fee_bps')),'seller_fixed':nonneg(ch.get('network_fee_credits')),'buyer_bps':nonneg(olds.get('buyer_bps')),'buyer_fixed':nonneg(olds.get('buyer_fixed'))}
    for k,v in money.items():
        if v is None:errors.append('money.'+k+' unavailable')
    for k,v in fees.items():
        if v is None:errors.append('fees.'+k+' unavailable')
    cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else cr.get('items',[]) if isinstance(cr,dict) else []
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    if not catalog:errors.append('catalog invalid or empty')
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=x.get('cert') if isinstance(x.get('cert'),dict) else {}
            units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nonneg(x.get('cost')),'storage_cost':nonneg(x.get('storage_cost')),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if 'units' not in inv:errors.append('inventory.units unavailable')
    rr=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    nxt=pick(pos(rr.get('opens_at')),pos(rr.get('next_supply_at')))
    if nxt is None:errors.append('next_supply_at unavailable')
    rules={'storage_per_day_bps':nonneg(pick(inv.get('storage_per_day_bps'),rr.get('storage_per_day_bps'),olds.get('storage_per_day_bps'))),'goods_hold_seconds':pos(pick(inv.get('goods_hold_seconds'),rr.get('goods_hold_seconds'),olds.get('goods_hold_seconds')))}
    due={'storage_due_credits':nonneg(pick(inv.get('storage_due_credits'),olds.get('storage_due_credits'))),'forum_due_credits':nonneg(pick(inv.get('forum_due_credits'),olds.get('forum_due_credits')))}
    for k,v in rules.items():
        if v is None:errors.append('rules.'+k+' unavailable')
    for k,v in due.items():
        if v is None:errors.append(k+' unavailable')
    launch={'capital_credits':nonneg(inv.get('start')),'acquired_units':nonneg(olds.get('launch',{}).get('acquired_units') if isinstance(olds.get('launch'),dict) else None),'spent_credits':nonneg(olds.get('launch',{}).get('spent_credits') if isinstance(olds.get('launch'),dict) else None)}
    for k,v in launch.items():
        if v is None:errors.append('launch.'+k+' unavailable')
    dm=raw.get('demand'); sig=dm if isinstance(dm,list) else dm.get('signals',dm.get('events',[])) if isinstance(dm,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    (d/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    (d/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':sorted(set(errors)),'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf-8')
    return {'ok':not errors,'errors':sorted(set(errors)),'catalog_count':len(catalog),'unit_count':len(units)}
