import json
from collections import Counter
from fractions import Fraction
from math import isfinite
from dataclasses import dataclass
from fractions import Fraction

WALLET_FLOOR = 5_000_000
MAX_LOT = 20


@dataclass(frozen=True)
class Decision:
    quantity: int
    opp_cost: Fraction
    expiry_cost: Fraction
    decision: str


def decide(*, sales_ab, total_margin, sale_count_with_cost, expired_ab, unit_cost,
           active_ab, available, seconds_until_replenishment, seconds_to_expiry,
           wallet, recent_expiry_cost, comparison_expiry_cost):
    """Stop when the next unit no longer saves more than its expected expiry cost."""
    values = (sales_ab,total_margin,sale_count_with_cost,expired_ab,unit_cost,active_ab,available,
              seconds_until_replenishment,seconds_to_expiry,wallet,recent_expiry_cost,comparison_expiry_cost)
    if any(type(value) is not int or value < 0 for value in values):
        return Decision(0,Fraction(0),Fraction(0),'evidence_unverified')
    if wallet<WALLET_FLOOR or recent_expiry_cost*2>comparison_expiry_cost*3:
        return Decision(0,Fraction(0),Fraction(0),'rollback_1_5')
    if not sales_ab or not unit_cost or sale_count_with_cost!=sales_ab or not seconds_to_expiry:
        return Decision(0,Fraction(0),Fraction(0),'evidence_unverified')
    rate=Fraction(sales_ab,86400)
    unit_margin=Fraction(total_margin,sales_ab)
    demand_before_restock=rate*seconds_until_replenishment
    demand_before_expiry=rate*seconds_to_expiry
    remaining_shortage=max(Fraction(0),demand_before_restock-active_ab)
    settled_risk=Fraction(expired_ab,sales_ab+expired_ab)
    opp=Fraction(0)
    expiry=Fraction(0)
    selected=0
    scope=min(MAX_LOT,available)
    for index in range(scope):
        sold_during_shortage=max(Fraction(0),min(Fraction(1),remaining_shortage-index))
        sold_before_expiry=max(Fraction(0),min(Fraction(1),demand_before_expiry-active_ab-index))
        next_opp=sold_during_shortage*unit_margin
        next_expiry=max(1-sold_before_expiry,settled_risk)*unit_cost
        if next_opp<=next_expiry:
            return Decision(selected,opp if selected else next_opp,expiry if selected else next_expiry,
                            'raise_until_marginal_break_even' if selected else 'keep_floor')
        opp+=next_opp
        expiry+=next_expiry
        selected+=1
    return Decision(selected,opp,expiry,'raise_to_cap' if selected else 'keep_floor')

REPLENISHMENT_HORIZON = 40*60


def compare_floor(facts, active, room, remaining_life, wallet, unit_cost=None):
    if not isinstance(facts,dict) or facts.get('unverified_expiries')!=0:
        return Decision(0,Fraction(0),Fraction(0),'evidence_unverified')
    return decide(**{key:facts.get(key) for key in ('sales_ab','total_margin','sale_count_with_cost',
                  'expired_ab','recent_expiry_cost','comparison_expiry_cost')},
                  unit_cost=facts.get('unit_cost') if unit_cost is None else unit_cost,
                  active_ab=active,available=room,seconds_until_replenishment=REPLENISHMENT_HORIZON,
                  seconds_to_expiry=remaining_life,wallet=wallet)


def cost_trace(result):
    return {'opp_cost':round(float(result.opp_cost),3),'expiry_cost':round(float(result.expiry_cost),3),
            'decision':result.decision,'opportunity_quantity':result.quantity}


def quote_opportunity(facts,active,units,total,now,wallet):
    if not units or any(type(unit.get('expires_at')) not in (float,int)
                        or not isfinite(unit['expires_at']) for unit in units):
        return Decision(0,Fraction(0),Fraction(0),'quote_expiry_unverified')
    cost=(total+len(units)-1)//len(units)
    if all(type(unit.get('cost')) is int and unit['cost']>0 for unit in units):
        goods=sum(unit['cost'] for unit in units)
        if goods>total:
            return Decision(0,Fraction(0),Fraction(0),'quote_cost_unverified')
        cost=max(unit['cost'] for unit in units)+(total-goods+len(units)-1)//len(units)
    else:
        return Decision(0,Fraction(0),Fraction(0),'quote_cost_unverified')
    return compare_floor(facts,active,len(units),int(min(unit['expires_at'] for unit in units)-now),wallet,cost)

HOUR=3600
PRIMARY_EGG_SKU="Gab7c8b3d"
def target_limit(shelf_hours, own_sales_6h, learned_bps=10000, market_sales_6h=0):
    if type(shelf_hours) not in (int,float) or not 0<shelf_hours<=96:
        return None
    scale = max(0,min(10000,learned_bps))
    sales = Fraction(own_sales_6h) if own_sales_6h>0 else Fraction(max(0,market_sales_6h),4)
    hard = int(Fraction(shelf_hours)*sales/18)
    return max(2,hard*scale//10000)

def read(path, default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

EXCLUDED_SEED={'G512d2147','G62e663e3','Gdd41552f','G1f5bc355','G35745411'}
def exclusions(root, owner, valid, now):
    path=root/'restock-exclusions.json'
    old=read(path,{})
    blocked=set(old.get('excluded',EXCLUDED_SEED))
    if not valid:
        return blocked
    current=set(owner)
    blocked=(blocked|(set(old.get('last_owner',()))-current))-current
    changed={'excluded':sorted(blocked),'last_owner':sorted(current)}
    if any(old.get(k)!=v for k,v in changed.items()):
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps({**changed,'updated_at':int(now)})+'\n')
        tmp.replace(path)
    return blocked

def cap_queues(context, units, owner_targets, previous, now, aliases, market=None, blocked=()):
    market=market or {}
    stock=Counter()
    ignored=Counter()
    ab=Counter()
    context.pop("primary_egg_ab_only",None)
    seen=set()
    for u in units:
        uid,expires=u.get('unit'),u.get('expires_at')
        if not uid or uid in seen or u.get('status','stock')!='stock' or u.get('grade') not in ('A','B','C'):
            continue
        if type(expires) in (int,float) and expires>now:
            seen.add(uid)
            if u.get('grade')=='C' and expires-now<24*HOUR:
                ignored[u['sku']]+=1
                continue
            stock[u['sku']]+=1
            if u['grade'] in ('A','B'):
                ab[u['sku']]+=1
    sold=Counter(r['data'].get('sku') for r in context['public'] if r['kind']=='settle'
                 and now-21600<r['ts']<=now
                 and str(r['data'].get('shop','')).rstrip('/').casefold() in aliases)
    metadata={u['sku']:u for u in context['catalog']}
    limits={}
    cuts=[]
    egg_has_other_lane=any(sku==PRIMARY_EGG_SKU for lane in ('confirmed','floor','trial')
                           for sku,_ in context[lane]) or PRIMARY_EGG_SKU in context.get('demand',{})
    egg_regular_count=sum(sku==PRIMARY_EGG_SKU for sku,_ in context['regular'])
    def choose(sku,qty,exact,lane):
        if sku in blocked:
            cuts.append({'sku':sku,'lane':lane,'before':qty,'after':0,'reason':'owner_excluded'})
            return 0
        item=metadata.get(sku,{})
        if item.get('kind')!='food':
            return qty
        shelf=item.get('shelf_hours')
        demand=market.get(sku,0)
        limit=target_limit(shelf,sold[sku],previous.get(sku,{}).get('target_scale_bps',10000),demand)
        if limit is None:
            return qty
        target=min(limit,owner_targets.get(sku,limit))
        room=limits.setdefault(sku,max(0,target-stock[sku]))
        allowed=min(qty,room)
        if exact and allowed<qty:
            allowed=0
        limits[sku]-=allowed
        reserve_ab=(context.get('primary_egg_ab_cap') is True and sku==PRIMARY_EGG_SKU
                    and lane=='regular' and qty>0 and room==0 and target>ab[sku]
                    and stock[sku]>ab[sku] and not egg_has_other_lane and egg_regular_count==1)
        if reserve_ab:
            allowed=1
            context['primary_egg_ab_only']=True
        if allowed<qty or reserve_ab:
            cuts.append({'sku':sku,'lane':lane,'before':qty,'after':allowed,'target':target,
                         'hard_limit':target_limit(shelf,sold[sku],10000,demand),'live_stock':stock[sku],
                         **({'reason':'egg_ab_only_c_occupied_cap','live_ab':ab[sku]} if reserve_ab else {}),
                         'short_c_ignored':ignored[sku],'sales_6h':sold[sku],'market_6h':demand})
        return allowed
    for lane in ('confirmed','floor','regular','trial'):
        result=[]
        for sku,qty in context[lane]:
            allowed=choose(sku,qty,lane=='confirmed',lane)
            if allowed:result.append((sku,allowed))
        context[lane]=result
    if 'demand' in context:
        context['demand']={sku:row for sku,row in context['demand'].items()
                           if choose(sku,row['qty'],True,'demand')}
    qty_by_sku=Counter()
    for lane in ('confirmed','floor','regular','trial'):
        for sku,qty in context[lane]:qty_by_sku[sku]+=qty
    context['plan']=[(sku,min(qty,qty_by_sku[sku])) for sku,qty in context['plan'] if qty_by_sku[sku]]
    return cuts


FLOOR_159={'Gab7c8b3d':3,'G02f9f99c':3,'G159be1f8':3,
           'G6e208aec':2,'G82c2dc86':2,'G045659e8':2}


RAISED_178={'Gab7c8b3d':5,'G159be1f8':5,'G02f9f99c':4,
            'G08f8a849':4,'G3c4127d8':2}
RICE_178={'G08f8a849','G3c4127d8'}

def floor_159(root, context, units, owner, learned, now, aliases, market, blocked):
    document=read(root/'primary-floor-159-evidence.json',{})
    marker=read(root/'primary-floor-159.json',{})
    if (not isinstance(marker,dict) or marker.get('enabled') is not True or not isinstance(document,dict)
            or document.get('complete') is not True or not isinstance(document.get('by_sku'),dict)
            or type(document.get('at')) is not int or not 0<=now-document['at']<=900
            or type(document.get('through_seq')) is not int or document['through_seq']<=0):
        return
    expansion=read(root/'primary-floor-178.json',{})
    disabled=expansion.get('disabled_skus',[]) if isinstance(expansion,dict) else None
    raised=(RAISED_178 if isinstance(expansion,dict) and expansion.get('enabled') is True
            and isinstance(disabled,list) and all(sku in RAISED_178 for sku in disabled if isinstance(sku,str))
            and all(isinstance(sku,str) for sku in disabled) else {})
    raised={sku:qty for sku,qty in raised.items() if sku not in disabled}
    early={sku for lane in ('confirmed','trial') for sku,_ in context[lane]}
    early|=set(context.get('booked',{}))|set(context.get('demand',{}))
    early.update(sku for sku,_ in context['floor'] if sku not in raised)
    long_orders={sku for sku,_ in context['brake'].get('long_stock',{}).get('orders',())}
    early.update(long_orders-(raised.keys() & RICE_178))
    floors=FLOOR_159|raised
    denied=set(blocked)|early|{sku for sku,info in context['brake'].get('blocked_plan',{}).items()
                              if info.get('reason') not in (None,'c_stock_cap')}
    active={}
    for row in units:
        uid,until=row.get('unit'),row.get('expires_at')
        if (uid and row.get('sku') in floors and row.get('status','stock')=='stock'
                and row.get('grade') in ('A','B','C') and type(until) in (int,float) and until>now):
            active[uid]=row
    by_ab=Counter(r['sku'] for r in active.values() if r['grade'] in ('A','B'))
    by_all=Counter(r['sku'] for r in active.values() if r['grade'] in ('A','B') or r['expires_at']-now>=24*HOUR)
    sold6=Counter(row['data'].get('sku') for row in context['public'] if row['kind']=='settle'
                  and now-21600<row['ts']<=now
                  and str(row['data'].get('shop') or '').casefold().rstrip('/') in aliases)
    catalogs={row['sku']:row for row in context['catalog']}
    offered={}
    for sku,target in floors.items():
        if sku not in owner or sku in denied or sku not in catalogs:
            continue
        fact=document['by_sku'].get(sku)
        if not isinstance(fact,dict):
            continue
        sales,expires,previous=(fact.get(key) for key in ('sales','expires','prior_expires'))
        if any(type(value) is not int or value<0 for value in (sales,expires,previous)):
            continue
        shelf=catalogs[sku].get('shelf_hours')
        expanded=(sku in raised and type(shelf) in (int,float) and shelf>=96
                  and (sku not in RICE_178 or sku in long_orders))
        cut=expires>0 and expires>=2*previous
        if cut or not expanded:
            target=FLOOR_159.get(sku,0)-int(cut and sku not in raised)
            expanded=False
        if sales<15 and (not expanded or sku not in RICE_178):
            continue
        projection=None
        opportunity=None
        if expanded and expansion.get('opportunity_enabled') is True:
            facts=document.get('opportunity',{}).get(sku)
            wallet=(context.get('floor_ctx') or {}).get('wallet')
            projection=compare_floor(facts,by_ab[sku],max(0,owner[sku]-by_all[sku]),int(shelf*3600),wallet)
            target=max(target,min(owner[sku],by_ab[sku]+projection.quantity))
            opportunity={'facts':facts,**cost_trace(projection)}
        missing=max(0,target-by_ab[sku])
        old_limit=target_limit(shelf,sold6[sku],learned.get(sku,{}).get('target_scale_bps',10000),market.get(sku,0))
        # The confirmed target may exceed an owner-list quantity, but never lifts the separate shelf cap.
        total_limit=owner[sku] if expanded else max(owner[sku],target)
        if old_limit is not None:
            total_limit=min(total_limit,old_limit)
        room=max(0,total_limit-by_all[sku])
        if missing and room:
            offered[sku]={'qty':missing,'room':room,'target':target,'stock_ab':by_ab[sku],
                          'sales_24h':sales,'reduced_for_expiry':cut,'source_seq':document['through_seq'],
                          **({'raised_178':True} if expanded else {}),
                          **({'opportunity_178':opportunity} if opportunity is not None else {})}
    if offered:
        context['brake']['primary_floor_159']=offered


def run(args,kit):
    return {'policy':'restock stock caps and owner exclusions'}
