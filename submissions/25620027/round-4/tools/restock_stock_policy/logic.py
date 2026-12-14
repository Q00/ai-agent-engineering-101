from collections import Counter
import re

SKU=re.compile(r'G[0-9a-f]{8}',re.I)
ORDER=['Gab7c8b3d','Gf8d2e56a','G42d033fd','G35745411','G02f9f99c',
       'G159be1f8','Gdd41552f','G5c96ee78','G0d8316fb','G0459ac4e']

def owner_rows(value):
    if not isinstance(value,list):return {},set(),[0]
    orders=Counter();target=set();invalid=[]
    for number,row in enumerate(value,1):
        if not (isinstance(row,dict) and SKU.fullmatch(str(row.get('sku') or ''))
                and type(row.get('qty')) is int and 1<=row['qty']<=20
                and row.get('mode') in (None,'target','purchase')):
            invalid.append(number)
            continue
        sku=row['sku'][0].upper()+row['sku'][1:].lower()
        orders[sku]+=row['qty']
        if row.get('mode')=='target':target.add(sku)
    return orders,target,invalid

def counts(units,now,quote):
    raw=Counter();ready=Counter();seen=set()
    for u in units:
        uid=u.get('unit');sku=u.get('sku');expiry=u.get('expires_at')
        if not uid or not sku or uid in seen or u.get('status','stock')!='stock':continue
        if u.get('kind')=='food' and (type(expiry) not in (int,float) or expiry<=now):continue
        seen.add(uid);raw[sku]+=1
        if u.get('grade') not in ('A','B') or u.get('kind')=='food' and expiry-now<=21600:continue
        q=quote(u)
        low=q.get('grade_floor',q.get('floor'));high=q.get('grade_ceiling',u.get('list_price'))
        if q.get('grade_eligible',True) and type(low) is int and type(high) is int and low<=high:ready[sku]+=1
    return raw,ready

def eligible(row,direct):
    price=row.get('list_price')
    if type(price) is not int:return False
    if row.get('kind')=='goods':return direct and 0<price<=50000 and row.get('sku')!='G7f82f04e'
    hours=row.get('shelf_hours')
    return row.get('kind')=='food' and price>=2500 and type(hours) in (int,float) and hours>=12

def sales_and_cap(rows,name,url,slot):
    aliases={name.casefold(),url.casefold().rstrip('/')}
    for r in rows:
        d=r['data']
        if r['kind']=='join' and d.get('name')==name and d.get('role')=='shop' and d.get('url'):
            aliases.add(d['url'].casefold().rstrip('/'))
    sales=Counter();net=0
    for r in rows:
        d=r['data'];amount=d.get('amount');fee=d.get('shop_fee')
        if r['kind']!='settle' or r['round']!=4 or not slot-21600<=r['ts']<slot or type(amount) is not int:continue
        sales[d.get('sku')]+=1
        if r['ts']>=slot-3600 and str(d.get('shop')).casefold().rstrip('/') in aliases and type(fee) is int and 0<=fee<=amount:
            net+=amount-fee
    return sales,net*70//100

def plan(catalog,owner,targets,invalid,raw,qualified,purchased,requests,surge,sales,priority):
    items={r['sku']:r for r in catalog}
    remaining={s:max(0,n-(qualified[s] if s in targets else purchased[s])) for s,n in owner.items()}
    orders={}
    for s,n in remaining.items():
        if n and s not in surge and eligible(items.get(s,{}),True):orders[s]=min(n,20)
    ordinary=[(s,1-raw[s]) for s in requests]+list(priority.items())+[(s,2-raw[s]) for s in ORDER]
    for s,n in ordinary:
        row=items.get(s,{})
        if s in owner or s in surge or sales[s]<5 or not eligible(row,s in requests):continue
        qty=min(n,3-raw[s],2 if row.get('kind')=='food' and row.get('shelf_hours',0)<=24 else 3)
        if qty>0:orders.setdefault(s,qty)
    return {'orders':list(orders.items()),'owner_left':remaining,'owner_invalid_rows':invalid}

def cap_qty(rolling,requested,owner):
    return max(0,min(requested,(80 if owner else 50)-rolling))

def run(args,kit):
    orders,targets,invalid=owner_rows(args.get('owner_buy_list'))
    return {'orders':orders,'targets':sorted(targets),'owner_invalid_rows':invalid}

def scope(value):
    return str(value or '').strip().casefold().rstrip('/')

def remember_costs(basis,units):
    exact=basis.setdefault('exact',{})
    for u in units:
        key,cost=u.get('unit'),u.get('cost')
        if isinstance(key,str) and key and type(cost) is int and cost>0:exact[key]=cost

def merge_basis(basis,rows,name,url):
    own={scope(name),scope(url),*basis.get('aliases',())}-{''}
    for row in rows:
        d=row['data']
        if row['round']==4 and row['kind']=='join' and d.get('role')=='shop' and scope(d.get('name'))==scope(name):
            if d.get('url'):own.add(scope(d['url']))
    basis['aliases']=sorted(own)
    lots=basis.setdefault('lots',{})
    for row in rows:
        d=row['data']
        if row['round']!=4 or row['kind']!='supply' or scope(d.get('shop')) not in own:continue
        n,units,amount=d.get('qty'),d.get('units'),d.get('total')
        if (type(n) is int and n>0 and isinstance(units,list) and len(units)==n and
                all(isinstance(u,str) for u in units) and len(set(units))==n and type(amount) is int and amount>0):
            lots[str(row['seq'])]={'qty':n,'units':units,'total':amount,'tx_hash':d.get('tx_hash')}
    return basis

def sold_basis(rows,basis,start,stop):
    sales=Counter();recent={};exact=dict(basis.get('exact',{}))
    own=set(basis.get('aliases',()))
    for row in rows:
        d=row['data'];at=row['ts']
        if row['round']!=4 or row['kind']!='settle' or scope(d.get('shop')) not in own or at>=stop:continue
        if at>=stop-10800 and d.get('sku'):sales[d['sku']]+=1
        uid=d.get('unit')
        if at>=start and uid:
            recent[uid]=row
            if type(d.get('cost')) is int and d['cost']>0:exact[uid]=d['cost']
    measured=sum(exact.get(u,0) for u in recent)
    missing=set(recent)-exact.keys()
    for lot in basis.get('lots',{}).values():
        batch=set(lot['units'])
        unknown=batch-exact.keys()
        if not unknown or not unknown<=missing:continue
        residual=lot['total']-sum(exact[u] for u in batch.intersection(exact))
        if residual>0:
            measured+=residual
            missing.difference_update(unknown)
    return measured,len(missing),sales

def brake(plan,catalog,rows,basis,slot,spent_rolling,ranked=False):
    sold,missing,speed=sold_basis(rows,basis,slot-3600,slot)
    listed={u['sku']:(u['list_price']*3+3)//4 for u in catalog if type(u.get('list_price')) is int and u['list_price']>0}
    minute=(slot+32400)%86400//60
    cap=sold if minute>=1380 or minute<390 else sold*6//5
    left=max(0,cap-spent_rolling)
    requested=sum(listed.get(s,0)*n for s,n in plan)
    ordered=sorted(plan,key=lambda item:-speed[item[0]]) if requested>left and not ranked else plan
    reduced=[]
    planned=0
    for sku,qty in ordered:
        price=listed.get(sku,0)
        if not price:continue
        take=min(qty,(left-planned)//price)
        if take:
            reduced.append((sku,take))
            planned+=take*price
    return reduced,{'sold_cost_60m':sold,'unproven_sold_units':missing,'cap_credits':cap,
                    'bought_60m_before_credits':spent_rolling,'remaining_credits':left,
                    'requested_credits':requested,'planned_credits':planned,
                    'estimate':'no_surge_goods_ceiling_75pct_of_retail','prioritized':requested>left}

def calendar(village,now):
    day=village.get('day')
    result={'observed_at':int(now),'world_day':day,'verified':False,'next_payday_at':None,'next_market_day_at':None}
    if (type(day) is not int or day!=int(now)//3600 or
            village.get('payday') is not (day%30==25) or village.get('market_day') is not (day%5==0)):
        return result
    result.update(verified=True,next_payday_at=(day+((25-day)%30 or 30))*3600,
                  next_market_day_at=(day+((-day)%5 or 5))*3600)
    return result

def limit_plan(plan,catalog,inventory,owner,raw,sales,receipts,now,protected=()):
    return runpy.run_path('tools/restock_stock_cap/logic.py')['limit_plan'](
        plan,catalog,inventory,owner,raw,sales,receipts,now,protected)


import runpy
TRIAL_GAS=205
def extras():
    return runpy.run_path('tools/restock_selection/logic.py')
def order_by_turnover(*args):
    return extras()['order_by_turnover'](*args)
def trial_group(*args):
    return extras()['trial_group'](*args)
def profitable_ab(*args):
    verify=extras().get('profitable_ab')
    return verify(*args) if verify else (set(),{})
def trial_key(row):
    return row.get('tx_hash') or str(row['seq'])
