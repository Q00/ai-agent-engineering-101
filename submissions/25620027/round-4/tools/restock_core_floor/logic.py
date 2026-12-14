import json

EGG='Gab7c8b3d'
KIMCHI='G02f9f99c'
FISH=('G0d8316fb','G045659e8','G82c2dc86')
TARGETS={**dict.fromkeys(FISH,3),KIMCHI:2,EGG:3}
MINIMUM={FISH[0]:4,FISH[1]:4,FISH[2]:3,KIMCHI:4,EGG:6}

def lot_decision(sku,units,qty,payday=False):
    grades=[u.get('grade') for u in units]
    if len(grades)!=qty or not grades or any(g not in ('A','B','C') for g in grades):return 'invalid_grades'
    c=grades.count('C')
    if c==len(grades):return 'blocked_c_only'
    if sku==EGG:
        if payday and c:return 'blocked_payday_ab_only'
        if 3*c>len(grades):return 'blocked_c_ratio'
    return 'accepted_ab'

def read(path):
    if not path.is_file():return {}
    data=json.loads(path.read_bytes())
    if not isinstance(data,dict):raise ValueError('invalid floor ledger')
    return data

def write(path,rows):
    tmp=path.with_suffix('.new')
    tmp.write_text(json.dumps(rows,ensure_ascii=False)+'\n')
    tmp.replace(path)

def active(root,now):
    rows=read(root/'restock-core-floor.json')
    if any(not isinstance(v,dict) or type(v.get('at')) is not int or
           type(v.get('bound')) is not int or v['bound']<0 for v in rows.values()):
        raise ValueError('invalid floor ledger rows')
    return {k:v for k,v in rows.items() if v.get('sku') in MINIMUM and now-3600<v['at']<=now+1}

def state(root,now,chain,wallet):
    unit=chain.get('credit_wei')
    if type(unit) is not int or unit<=0:return None
    rows=active(root,now)
    threshold=3800*10**18//unit
    gas=(205*10**15+unit-1)//unit
    cap=100*10**18//unit
    paid=sum(r['bound'] for r in rows.values() if r.get('state')=='settled')
    pending=sum(r['bound'] for r in rows.values() if r.get('state')!='settled')
    return {'at':int(now),'rows':rows,'wallet':wallet,'threshold':threshold,'gas':gas,
            'cap':cap,'used':paid,'pending':pending,'remaining':max(0,min(cap-paid-pending,wallet-threshold))}

def egg_limits(ledger,aliases,now,receipts=(),stock_ab=None):
    sold=set();bought={}
    egg_units=set()
    for row in ledger:
        data=row['data']
        if (row['round']==4 and row['kind']=='supply' and data.get('sku')==EGG
                and str(data.get('shop','')).casefold().rstrip('/') in aliases):
            egg_units.update(data.get('units') or ())
    for row in ledger:
        data=row['data']
        sku=data.get('sku') or (EGG if data.get('unit') in egg_units else None)
        if (row['round']!=4 or not now-3600<=row['ts']<=now or sku!=EGG
                or str(data.get('shop','')).casefold().rstrip('/') not in aliases):continue
        if row['kind']=='settle' and data.get('grade') in ('A','B'):
            sold.add(data.get('unit') or data.get('checkout_hash') or row['seq'])
        elif row['kind']=='supply' and type(data.get('qty')) is int:
            bought[data.get('tx_hash') or row['seq']]=data['qty']
    hour_cap=len(sold)+2
    rolling=max(0,hour_cap-sum(bought.values()))
    this_window=sum(r['qty'] for r in receipts if r['sku']==EGG)
    window_cap=max(0,min(3,hour_cap)-this_window)
    low_stock=type(stock_ab) is int and stock_ab<=2
    return {'sales_ab':len(sold),'buy_qty_60m':sum(bought.values()),'sales_plus_two':hour_cap,
            'rolling_room':rolling,'buy_qty_this_window':this_window,'window_room':window_cap,
            'stock_ab':stock_ab,'floor_room':min(window_cap,max(rolling,int(low_stock)))}

def egg_room(ledger,aliases,now):
    return egg_limits(ledger,aliases,now)['rolling_room']


def orders(catalog,inventory,receipts,available,signal,ledger,aliases,slot,surge,sales,kimchi_max=2):
    if not available or available['remaining']<=available['gas']:return []
    good={sku:set() for sku in MINIMUM}
    for u in inventory:
        sku=u.get('sku')
        if (sku in good and u.get('unit') and u.get('status','stock')=='stock' and u.get('grade') in ('A','B')
                and (u.get('expires_at') or 0)>slot+1800):good[sku].add(u['unit'])
    actual=[]
    for sku,goal in MINIMUM.items():
        if sku not in catalog or sku in surge:continue
        ceiling=kimchi_max if sku==KIMCHI else TARGETS[sku]
        remaining=ceiling-sum(r['qty'] for r in receipts if r['sku']==sku)
        qty=min(remaining,goal-len(good[sku]))
        if sku==EGG:
            # Low stock can recover one unit despite prior-window purchases.
            qty=min(qty,egg_limits(ledger,aliases,available.get('at',slot),receipts,len(good[sku]))['floor_room'])
        if qty>0:actual.append((sku,qty))
    return actual

def room(root,now,ctx,spent):
    rows=active(root,now)
    return max(0,min(ctx['cap']-sum(r['bound'] for r in rows.values()),
                     ctx['wallet']-ctx['threshold']-spent)-ctx['gas'])

def reserve(root,slot,sku,now,value,gas):
    if sku not in MINIMUM:raise ValueError('SKU outside owner-approved floor')
    rows=active(root,now)
    key=f'{slot}:{sku}'
    if key in rows:raise ValueError('floor order already reserved')
    rows[key]={'at':int(now),'bound':value+gas,'sku':sku,'slot':slot,'state':'pending'}
    write(root/'restock-core-floor.json',rows)
    return key

def finish(root,key,now,actual=None,keep=False):
    rows=active(root,now)
    prev=rows.get(key)
    if not prev or keep:return
    if actual:
        # Keep the confirmed supply debit and its chain expense together.
        total=actual['total']+actual['gas']
        if total>prev['bound']:raise ValueError('confirmed floor debit exceeded authorization')
        rows[key]={**prev,'at':int(actual.get('ts',now)),'bound':total,'state':'settled','tx_hash':actual['tx_hash'],
                   'qty':actual['qty'],'seq':actual['seq'],'supply_total':actual['total'],'gas':actual['gas']}
    else:
        rows.pop(key,None)
    write(root/'restock-core-floor.json',rows)

def extra_general(available):
    if not available:return 0
    return sum(v['gas'] if v.get('state')=='settled' else v['bound'] for v in available['rows'].values())

def summary(available,floor):
    return {'planned':dict(floor),'cap':available['cap'] if available else 0,
            'wallet':available['wallet'] if available else None,
            'used_before':available['used'] if available else 0,
            'pending_reserved':available.get('pending',0) if available else 0,'actual':[]}

def run(args,kit):
    return {'skus':TARGETS}

def evaluate_fish_score(card,fish):
    if card.get('schema')!=2 or card.get('window_h')!=6 or card.get('reliable') is not True:
        return None
    summary=[r for r in card.get('rows',[]) if r.get('sku') in fish]
    money=('bought_cost_credits','expiry_cost_credits','net_credits','short_fish_expiry_cost_credits')
    if {r['sku'] for r in summary}!=set(fish) or any(
            any(type(r.get(k)) is not int for k in money) for r in summary):
        return None
    report={k:sum(r[k] for r in summary) for k in money}
    bought,expired=report['bought_cost_credits'],report['expiry_cost_credits']
    if bought<0 or expired<0:return None
    report['expiry_to_bought']=expired/bought if bought else None
    if bought and 10*expired>=bought:
        report['reason']='fish_expiry_capital_ratio'
    elif report['net_credits']<0:
        report['reason']='fish_combined_net_negative'
    return report

def fish_floor_hours(root, fish, now):
    state=root/'core-fish-lifetime.json'
    try:
        guard=json.loads(state.read_text())
        assert guard['hours'] in (6,12) and type(guard['started_at']) is int
    except FileNotFoundError:
        guard={'hours':6,'started_at':int(now)}
    except (ValueError,TypeError,KeyError,AssertionError):
        return 12
    if guard['hours']==12:return 12
    try:
        card=json.loads((root/'core-fish-scorecard-v2.json').read_text())
        end=card['through']
        report=evaluate_fish_score(card,fish) if type(end) is int and guard['started_at']+21600<=end<=now and now-end<=900 else None
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        report=None
    if report is not None and guard.get('scorecard_through',0)<end:
        guard.update(scorecard_through=end,**report)
        if report.get('reason'):
            guard.update(hours=12,rolled_back_at=int(now))
    tmp=state.with_suffix('.tmp')
    tmp.write_text(json.dumps(guard,ensure_ascii=False)+'\n')
    tmp.replace(state)
    return guard['hours']

def quote_life_ok(units, at, hours):
    return bool(units) and all(type(u.get('expires_at')) in (int,float)
                               and u['expires_at']>=at+hours*3600 for u in units)
