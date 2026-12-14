import json
from collections import Counter,defaultdict

def scope(v):
    return str(v or '').strip().casefold().rstrip('/')

def turnover(rows,basis,now):
    own=set(basis.get('aliases',()))
    admitted={};sold=set()
    for row in rows:
        if row['round']!=4 or not now-43200<=row['ts']<now:continue
        d=row['data']
        if scope(d.get('shop')) not in own:continue
        if row['kind']=='supply' and d.get('sku'):
            for uid in d.get('units',[]) or []:admitted[uid]=d['sku']
        elif row['kind']=='settle' and d.get('unit'):sold.add(d['unit'])
    totals=Counter(admitted.values())
    fulfilled=Counter(sku for uid,sku in admitted.items() if uid in sold)
    return {k:(fulfilled[k],n) for k,n in totals.items()}

def order_by_turnover(plan,rows,basis,now):
    scores=turnover(rows,basis,now)
    def score(row):
        sold,total=scores.get(row[0],(0,0))
        return (sold/total,sold) if total else (0,0)
    return sorted(plan,key=score,reverse=True),scores

TRIAL_GAS=205
TRIAL_CAP=30000
TRIAL_SKUS={'G0746760c','G0467ce40','G3c4127d8','G08f8a849','G11a4a7fe','G2b27288a'}

def trial_group(plan,catalog,owner,sales,rolling):
    allowed={r['sku'] for r in catalog if r['sku'] in TRIAL_SKUS and r.get('kind')=='food'
             and r.get('shelf_hours',0)>=168 and owner.get(r['sku'],0)>0 and sales[r['sku']]>=5}
    costs={r['sku']:(r['list_price']*3+3)//4 for r in catalog if r['sku'] in allowed}
    spent=sum(x['total']+TRIAL_GAS for x in rolling if x['sku'] in TRIAL_SKUS)
    balance=max(0,TRIAL_CAP-spent)
    regular=[]; separate=[]; estimate=0
    for sku,n in plan:
        if sku not in allowed:
            regular.append((sku,n))
            continue
        affordable=max(0,min(n,(balance-estimate-TRIAL_GAS)//costs[sku]))
        if affordable:
            separate.append((sku,affordable))
            estimate+=costs[sku]*affordable+TRIAL_GAS
    return regular,separate,{'eligible':sorted(allowed),'spent_before':spent,'remaining':balance,
                             'planned_credits':estimate,'actual_credits':0,'skus':[s for s,_ in separate]}

def trial_key(row):
    return row.get('tx_hash') or str(row['seq'])

def profitable_ab(rows,basis,end):
    own=set(basis.get('aliases',()))
    exact=basis.get('exact',{})
    lots={uid:max(1,(r['total']+r['qty']-1)//r['qty']) for r in basis.get('lots',{}).values()
          if type(r.get('total')) is int and type(r.get('qty')) is int and r['qty']>0 for uid in r['units']}
    all_units={}
    parsed=defaultdict(Counter)
    paid=set();expired=set();supplies=set()
    for row in rows:
        d=row['data']
        if row['round']!=4 or row['kind']!='supply' or scope(d.get('shop')) not in own:continue
        k=d.get('sku')
        for u in d.get('units') or ():all_units[u]=k
        if not end-21600<=row['ts']<end or type(d.get('qty')) is not int or not k:continue
        receipt=d.get('tx_hash') or row['seq']
        if receipt in supplies:continue
        supplies.add(receipt)
        parsed[k]['bought']+=d['qty']
        parsed[k]['gas']+=205
    for row in rows:
        d=row['data']
        if row['round']!=4 or not end-21600<=row['ts']<end:continue
        if row['kind']=='settle':
            uid=d.get('unit');sku=d.get('sku') or all_units.get(uid);amount=d.get('amount')
            if not sku or scope(d.get('shop')) not in own or type(amount) is not int:continue
            ident=uid or d.get('checkout_hash') or row['seq']
            if ident in paid:continue
            paid.add(ident)
            item=parsed[sku]
            item['ab_sold']+=d.get('grade') in ('A','B')
            item['revenue']+=amount
            item['fee']+=(amount+99)//100+210
            cost=d.get('cost') or exact.get(uid) or lots.get(uid)
            if type(cost) is not int or cost<=0:item['unknown']+=1
            else:item['cogs']+=cost
        elif row['kind']=='expire' and scope(d.get('shop')) in own:
            units=d.get('units') or ()
            skus=d.get('skus') or ()
            for idx,uid in enumerate(units):
                sku=all_units.get(uid) or (skus[idx] if len(skus)==len(units) else None)
                if not sku or uid in expired:continue
                expired.add(uid)
                public_cost=d.get('cost') if len(units)==1 else None
                item=parsed[sku];cost=public_cost or exact.get(uid) or lots.get(uid)
                if type(cost) is not int or cost<=0:item['unknown']+=1
                else:item['exp_loss']+=cost
    activity={}
    allowed=set()
    for sku,item in parsed.items():
        bought=item['bought'];sold=item['ab_sold']
        net=item['revenue']-item['cogs']-item['fee']-item['gas']-item['exp_loss']
        activity[sku]={'ab_sold':sold,'bought':bought,'net':net,'unknown':item['unknown']}
        if bought and sold*5>=bought*4 and net>0 and not item['unknown']:allowed.add(sku)
    for sku in ('Gab7c8b3d','G02f9f99c'):
        row=activity.get(sku)
        if row is None or row['unknown']>0:
            allowed.add(sku)
            activity[sku]={**(row or {}),'decision':'missing_profit_data_owner_fallback'}
    return allowed,activity

def read(path,fallback):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return fallback

def save(path,obj):
    temp=path.with_suffix('.new')
    temp.write_text(json.dumps(obj,ensure_ascii=False)+'\n')
    temp.replace(path)

def history(ledger,get,since):
    pages=list(ledger['history'](get,since))
    if not pages or not pages[-1][2]:raise ValueError('incomplete supply history')
    return [r for batch,_,_ in pages for r in batch]

def supply_total(rows,shop,start,end):
    by_tx={}
    for r in rows:
        d=r['data']
        if r['kind']!='supply' or d.get('shop')!=shop or not start<=r['ts']<end:continue
        key=d.get('tx_hash') or r['seq']
        fees=(d['total'],d.get('storage',0),d.get('fees',0))
        if not all(type(v) is int and v>=0 for v in fees):raise ValueError('invalid supply debit')
        by_tx[key]={'seq':r['seq'],'ts':r['ts'],'sku':d['sku'],'qty':d['qty'],
                    'total':sum(fees),'tx_hash':d.get('tx_hash'),'units':d.get('units',[])}
    return list(by_tx.values())

def remember(root,slot,end,planned,receipts,cap,next_at,brake=None):
    p=root/'restock-windows.json'; index=read(p,{})
    current=index.get(str(slot),{})
    index[str(slot)]={'slot':slot,'closes_at':end,'eligible':max(planned,current.get('eligible',0)),
                     'bought':len(receipts),'spent':sum(x['total'] for x in receipts),
                     'cap':cap,'complete':next_at>=end}
    if brake is not None:
        index[str(slot)]['purchase_brake']={**brake,'actual_credits':brake.get('regular_actual',index[str(slot)]['spent'])}
    save(p,dict(sorted(index.items(),key=lambda k:int(k[0]))[-180:]))

def gas_proof(root,rows):
    path=root/'supply-gas-units.json';out=read(path,{})
    for r in rows:
        n=r['qty']
        if not r['tx_hash'] or n<=0 or len(r['units'])!=n:continue
        for u in r['units']:
            if isinstance(u,str):out[u]={'credits':(205+n-1)//n,'qty':n,'source':'public_supply_batch'}
    save(path,out)

def live_plan(regular,trial,turn):
    first=[r for r in regular if turn.get(r[0],(0,0))[0]>0]
    return first+trial+[r for r in regular if r not in first]

def run(args,kit):
    return {'supported': True}
