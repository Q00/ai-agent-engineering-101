import json
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from math import isfinite
HOUR=3600
def target_limit(shelf_hours, own_sales_6h, learned_bps=10000, market_sales_6h=0):
    if type(shelf_hours) not in (int,float) or not 0<shelf_hours<=96:
        return None
    scale = max(0,min(10000,learned_bps))
    sales = Fraction(own_sales_6h) if own_sales_6h>0 else Fraction(max(0,market_sales_6h),4)
    hard = int(Fraction(shelf_hours)*sales/18)
    return max(2,hard*scale//10000)

def quote_gate(units, ab_median, now, expected_qty, sku=None):
    """Fail closed on missing unit-level 402 evidence, without relaxing other lane rules."""
    if type(expected_qty) is not int or expected_qty<1 or not isinstance(units,list) or len(units)!=expected_qty:
        return False,"quote_units_unknown"
    for row in units:
        if not isinstance(row,dict) or row.get("grade") not in ("A","B","C"):
            return False,"quote_grade_unknown"
        if row["grade"]!="C":
            continue
        if ab_median is None or ab_median<=0:
            return False,"ab_median_unknown"
        cost, expires = row.get("cost"), row.get("expires_at")
        if type(cost) is not int or cost<=0 or 10*cost>7*ab_median:
            return False,"c_cost_over_70_pct"
        if type(expires) not in (int,float) or not isfinite(expires) or expires-now<(min(72*HOUR,1797260340-int(now)+600) if sku=="G5c96ee78" and now<1797260340 else 72*HOUR):   # C-039 주인 "ㅇㅇ 낮춰": 두부 C만 하한 min(72h, 23:59+10분)
            return False,"c_life_below_72h"
    return True,None

def read(path, default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def record(root, row):
    with (root/'c-prevention-windows.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(row,ensure_ascii=False)+'\n')

EXCLUDED_SEED={'G512d2147','G62e663e3','Gdd41552f','G1f5bc355','G35745411'}
STRICT_C={'Gab7c8b3d'}
KIMCHI_C1='G02f9f99c'  # C-022 owner approval 12/13: exactly one C mixed, C cost<=70% median, life>=72h
FISH={'G0d8316fb','G045659e8','G82c2dc86'}

def night_quote_gate(sku, units, median, now, quantity, turnover, fish=None, fish_enabled=False, egg=None, egg_module=None):
    if isinstance(units,list) and len(units)==quantity and all(
            isinstance(u,dict) and u.get('grade') in ('A','B','C') for u in units):
        c_count=sum(u['grade']=='C' for u in units)
        if c_count and sku=='Gab7c8b3d' and egg_module is not None:
            if c_count!=1 or len(units)<2:
                return False,'c_exception_requires_exactly_one_mixed'
            expected=egg_value(units,egg,now,egg_module)
            if expected is None:
                return False,'egg_mixed_profit_unproven'
            return (True,None) if expected>0 else (False,'egg_mixed_profit_not_positive')
        if c_count and sku==KIMCHI_C1:
            if c_count!=1 or len(units)<2:
                return False,'c_exception_requires_exactly_one_mixed'
            if median is None or median<=0:
                return False,'c_reference_missing'
            return quote_gate(units,median,now,quantity,sku)
        if c_count and sku in STRICT_C:
            return False,'strict_c_rejected'
        if c_count and sku in FISH:
            try:
                from runpy import run_path
                module=run_path('tools/restock_fish_mixed/logic.py')
            except OSError:
                return False,'fish_mixed_profit_unproven'
            return module['fish_gate'](units,fish,now,fish_enabled)
        if c_count and turnover>=.5:
            if c_count==1 and len(units)>1:
                c=next(u for u in units if u['grade']=='C')
                if (type(c.get('cost')) is not int or c['cost']<=0 or not isinstance(c.get('expires_at'),(int,float))
                        or not isfinite(c['expires_at']) or c['expires_at']<=now):
                    return False,'c_exception_evidence_invalid'
                return True,None
            return False,'c_exception_requires_exactly_one_mixed'
    return quote_gate(units,median,now,quantity,sku)

def egg_value(units, evidence, now, module):
    if (isinstance(evidence,dict) and evidence.get('c_sold')==0
            and type(evidence.get('c_expired')) is int and evidence['c_expired']>=4):
        # A confirmed p=0 leaves no C sale term, even in the absence of a C settlement.
        evidence={**evidence,'grade_net':{'C':0,**evidence.get('grade_net',{})}}
    return module['egg_expectation'](units,evidence,now)

# Rejections that are about the C units of an otherwise valid lot.  Unit-data errors stay rejections.
MIXED_LOT_KEEP = frozenset({'quote_units_unknown', 'quote_grade_unknown', 'c_exception_evidence_invalid'})
LONG_C_REASONS = frozenset({'long_c_cost_over_limit_or_unproven', 'long_c_life_below_72h'})


def mixed_lot_quote_gate(gate, root, slot):
    def checked(sku, units, median, now, quantity, *args):
        accepted, reason = gate(sku, units, median, now, quantity, *args)
        if accepted or reason in MIXED_LOT_KEEP:
            return accepted, reason
        if _mixed_lot_accept(root, sku, units, now, slot):
            return True, None
        return accepted, reason
    return checked


def scoped_quote_gate(egg_ab_only):
    if not egg_ab_only:
        return night_quote_gate

    def gate(sku, units, median, now, quantity, *args):
        if sku=='Gab7c8b3d' and (quantity!=1 or not isinstance(units,list) or len(units)!=1
                                or not isinstance(units[0],dict) or units[0].get('grade') not in ('A','B')):
            return False,'egg_ab_only_c_occupied_cap'
        return night_quote_gate(sku,units,median,now,quantity,*args)

    return gate


def connect(root, context, units, kit, now, post, clock, result,planning=None):
    from runpy import run_path
    if planning is None:
        planning=run_path('tools/restock_prevention_plan/logic.py')

    raw=read(root/'owner-buy-list.json',None)
    owner,targets,invalid=context['policy']['owner_rows'](raw)
    blocked=planning['exclusions'](root,owner,isinstance(raw,list) and not invalid,now)
    veg=context.get('vegetable_trial',set())&set(context.get('demand',{}))
    regular_skus={sku for lane in ('plan','confirmed','floor','regular','trial') for sku,_ in context[lane]}
    trial_exceptions=veg-regular_skus
    learned=read(root/'week1/learned-params.json',{}).get('disposal',{})
    aliases={str(v).rstrip('/').casefold() for v in [kit.name,kit.shop_url,*context['basis'].get('aliases',[])]}
    reference=read(root/'c-prevention-market.json',{})
    fresh=type(reference.get('at')) is int and -60<=now-reference['at']<=1800
    market=reference.get('market_sales_6h',{}) if fresh else {}
    policy=read(root/'primary-restock-morning.json',{})
    egg_module=None
    primary_active=type(policy.get('starts_at')) is int and 0<policy['starts_at']<=now
    if primary_active:
        egg_module=run_path('tools/restock_primary_ab/logic.py')
        context['brake']['egg_ev_enabled']=True
    long_guard=None
    separate=set()
    if (root/'long-restock-policy.json').is_file():
        long_guard=run_path('tools/restock_long_stock/logic.py')
        long_state=long_guard['setup'](root,context,units,owner,blocked,now,kit.name)
        separate=set(long_state.get('rows',{}).get('separate_skus',()))
    if (root/'primary-ab-experiment.json').is_file():
        annotate=(egg_module or run_path('tools/restock_primary_ab/logic.py'))['annotate']
        if primary_active:
            annotate(root,context,units,owner,aliases,blocked|separate,now,policy,reference)
        else:
            annotate(root,context,units,owner,aliases,blocked|separate,now)
    context['primary_egg_ab_cap']=primary_active
    try:
        cuts=planning['cap_queues'](context,units,{s:owner[s] for s in targets},learned,now,aliases,market,blocked-trial_exceptions)
    finally:
        # The caller passes every context key into the official buy_window signature.
        context.pop('primary_egg_ab_cap',None)
        egg_ab_only=context.pop('primary_egg_ab_only',False)
    if (root/'primary-floor-159.json').is_file():
        floor_159=planning.get('floor_159')
        if floor_159:
            floor_159(root,context,units,owner,learned,now,aliases,market,blocked)
    slot=context['slot']
    long_orders=context['brake'].get('long_stock',{}).get('orders',())
    context['plan'].extend(long_orders)
    result['c_prevention']={'cuts':cuts,'planned_qty_reduced':sum(r['before']-r['after'] for r in cuts)}
    result['plan']=[{'sku':s,'qty':n} for s,n in context['plan'][:20]]
    if 'demand' in context:
        result['demand_trials']=list(context['demand'].values())
    record(root,{'at':int(now),'slot':slot,'event':'plan',**result['c_prevention']})
    handler=run_path('tools/restock_supply_quote_result/logic.py')['bind']
    rice_offer = None
    fast_requote=strategy_on(root,'rice_requote_116','rice-requote-116.json')
    target_longs=set()
    raw_post = post
    def capture_rice(body):
        nonlocal rice_offer
        result = raw_post(body)
        if body.get('sku') == 'G08f8a849' or fast_requote and body.get('sku') in target_longs:
            rice_offer = None
            if result.status_code == 402:
                try:
                    rice_offer = result.json()
                except ValueError:
                    pass
        return result
    post = capture_rice
    if long_guard:
        target_longs=set(targets)&long_guard['long_skus'](context['catalog'])
        rice_median=reference.get('medians',{}).get('G08f8a849') if fresh else None
        def rice_c1_check(lot):
            # C-020: the same C checks long_quote runs after the guard (quote_check), on this lot.
            return long_guard['quote_check'](lot,len(lot),Fraction(rice_median) if rice_median else None,clock()) is None
        post=long_guard['guard_targeted'](root,post,clock,slot,target_longs,record,rice_c1_check)
    guarded=handler(root,post,clock,blocked-trial_exceptions,reference,fresh,slot,egg_module,FISH,read,record,
                    mixed_lot_quote_gate(scoped_quote_gate(egg_ab_only),root,slot),egg_value,units)
    economics=run_path('tools/restock_quote_economics/logic.py')
    catalog={item['sku']:item for item in context['catalog']}
    designated=economics['owner_prices'](read(root/'owner-prices.json',[]))
    medians=reference.get('medians',{}) if fresh else {}
    approval=read(root/'supply-economics-policy-43.json',{})
    owner_scope=frozenset(owner) if not invalid else frozenset()
    experiment=None
    if (root/'purchase-stockout-trial.json').is_file() and 'stockout_trial_context' in economics:
        experiment=economics['stockout_trial_context'](units,slot, now)
    general=economics['bind'](root,guarded,slot,clock,catalog,context['market'],medians,designated,
                               enforce=approval.get('mode')=='common_115_percent',owner_scope=owner_scope, **({"trial":experiment} if experiment is not None else {}))
    if not long_orders:
        return general
    import httpx
    long_skus={sku for sku,_ in long_orders}
    long_economic_gate=economics['bind'](root,guarded,slot,clock,catalog,context['market'],medians,designated,
                                         enforce=True,owner_scope=owner_scope, **({"trial":experiment} if experiment is not None else {}))
    def long_quote(body):
        sku=body.get('sku')
        if sku not in long_skus:
            return general(body)
        response=long_economic_gate(body)
        if (sku=='G08f8a849' or fast_requote) and sku in target_longs and isinstance(rice_offer,dict):
            qty=body.get('qty')
            mixed=(response.status_code==422
                   and long_guard['targeted_grade'](rice_offer.get('units'),qty)=='long_target_ab_only'
                   and response.json().get('error')=='long_target_ab_only')
            if mixed and sku in economics['STOCKOUT_PRIMARY']:
                rejected_token=rice_offer.get('quote')
                if isinstance(rejected_token,str) and rejected_token.startswith('q-'):
                    response.extensions['long_primary_c_rejection']=sha256(rejected_token.encode()).hexdigest()
                record_long_primary_rejection(root, slot, sku, rice_offer, qty, catalog[sku],
                                              context['market'], medians, designated, economics, clock())
            if fast_requote and mixed:
                item=rice_offer.get('quote')
                if isinstance(item,str) and item.startswith('q-'):
                    count=sum(u['grade'] in ('A','B') for u in rice_offer['units'])
                    if count:
                        response.extensions['rice_requote']=(item,min(count,qty))
            else:
                prices=economics['owner_prices'](read(root/'owner-prices.json',[]))
                proof=rice_terms(rice_offer,qty,catalog[sku],context['market'],medians,prices,economics['pricing'],clock(),
                                 sku=sku,allow_goods=fast_requote and sku!='G08f8a849')
                apply_owner_requote_proof(response,rice_offer,qty)
                if sku in economics['STOCKOUT_PRIMARY']:
                    apply_stockout_requote_proof(response,rice_offer,sku,qty)
                if proof:
                    count,total=proof
                    if mixed and count:
                        response.extensions['rice_requote']=(rice_offer['quote'],min(2,count))
                    elif response.status_code==402 and count==qty and all(u['grade'] in ('A','B') for u in rice_offer['units']):
                        response.extensions['rice_requote_verified']=(rice_offer['quote'],total)
        if response.status_code!=402:
            return response
        payload=response.json()
        median=reference.get('medians',{}).get(sku) if fresh else None
        failed=long_guard['quote_check'](payload.get('units'),body.get('qty'),Fraction(median) if median else None,clock())
        if failed in LONG_C_REASONS and _mixed_lot_accept(root,sku,payload.get('units'),clock(),slot):
            failed=None
        record(root,{'at':int(clock()),'slot':slot,'event':'long_quote','sku':sku,'qty':body.get('qty'),
                     'accepted':not failed,'reason':failed,'grades':[u.get('grade') for u in payload.get('units',[]) if isinstance(u,dict)]})
        return httpx.Response(422,json={'error':failed}) if failed else response
    return long_quote

def run(args,kit):
    return {'supported':'short-life stock limit and C quote validation'}


def apply_owner_requote_proof(response,offer,qty):
    verified=response.extensions.get('p1_172_verified')
    units=offer.get('units')
    if (response.status_code==402 and isinstance(verified,tuple)
            and verified==(offer.get('quote'),offer.get('total')) and isinstance(units,list)
            and len(units)==qty and all(isinstance(u,dict) and u.get('grade') in ('A','B') for u in units)):
        response.extensions['rice_requote_verified']=verified


def record_long_primary_rejection(root, slot, sku, offer, qty, metadata, market, medians, owners, economics, now):
    token=offer.get('quote')
    if not isinstance(token,str) or not token.startswith('q-'):
        return
    try:
        prices=[]
        for unit in offer['units']:
            uid=unit.get('unit') or unit.get('id')
            if unit['grade'] not in ('A','B') or not isinstance(uid,str) or not uid:
                continue
            facts=economics['pricing']({**unit,'sku':sku},metadata,market,qty,medians,owners)
            prices.append({'unit':sha256(uid.encode()).hexdigest()[:12],'grade':unit['grade'],
                           'floor':facts.get('floor'),'ceiling':facts.get('market_cap'),
                           'decision':facts.get('decision')})
        economics['append'](root/'restock-sellable-floor.jsonl',[{
            'event':'long_primary_grade_rejection','slot':slot,'sku':sku,'at':int(now),
            'quote_digest':sha256(token.encode()).hexdigest()[:12],
            'price_diagnostics':prices,'reason':'long_target_ab_only'}])
    except (OSError,ValueError,TypeError,KeyError):
        return


def apply_stockout_requote_proof(response,offer,sku,qty):
    proof=response.extensions.get('r4_purchase_stockout_exact')
    units=offer.get('units')
    token,total=offer.get('quote'),offer.get('total')
    if (response.status_code!=402 or qty!=1 or not isinstance(proof,dict)
            or not isinstance(token,str) or not token.startswith('q-')
            or type(total) is not int or total<=0 or not isinstance(units,list)
            or len(units)!=1 or not isinstance(units[0],dict)):
        return
    unit=units[0]
    identity=unit.get('unit') or unit.get('id')
    if (isinstance(identity,str) and identity and unit.get('grade') in ('A','B')
            and proof.get('quote_digest')==sha256(token.encode()).hexdigest()
            and proof.get('sku')==sku and unit.get('sku',sku)==sku and proof.get('unit')==identity
            and proof.get('grade')==unit['grade'] and proof.get('cost')==unit.get('cost')
            and proof.get('total_quote')==total):
        response.extensions['rice_requote_verified']=(token,total)


def rice_terms(offer,qty,metadata,market,medians,prices,pricing,now,*,sku='G08f8a849',allow_goods=False):
    units=offer.get('units')
    quote=offer.get('quote')
    total=offer.get('total')
    if (not isinstance(quote,str) or not quote.startswith('q-') or not isinstance(units,list)
            or not units or len(units)!=qty or type(total) is not int
            or any(not isinstance(u,dict) or u.get('grade') not in ('A','B','C')
                   or type(u.get('cost')) is not int or u['cost']<=0 for u in units)
            or total<sum(u['cost'] for u in units)):
        return None
    count=0
    for u in units:
        if u['grade']=='C':
            continue
        # Use standalone gas for the mixed lot; the new lot gets its own qty calculation.
        lot=1 if any(x['grade']=='C' for x in units) else qty
        result=pricing({**u,'sku':sku},metadata,market,lot,medians,prices)
        owner=result.get('owner_price')
        if type(owner) is not int or owner<=0 or result.get('floor') is None:
            return None
        expiry=u.get('expires_at')
        life_ok=(type(expiry) in (int,float) and isfinite(expiry) and expiry>=now+12*3600
                 or allow_goods and metadata.get('kind')=='goods' and expiry is None)
        if life_ok and result.get('decision')=='eligible' and owner>=result['floor']:
            count+=1
    return count,total


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()


def _mixed_lot_accept(root, sku, units, now, slot=None):
    """Ask the one mixed C lot decision (restock_quote_economics.mixed_lot_gate). Off -> False."""
    try:
        import json as _json
        from pathlib import Path as _Path
        marker = _json.loads((_Path(root) / 'mixed-lot-autonomy.json').read_bytes())
        if not isinstance(marker, dict) or marker.get('enabled') is not True:
            return False
        from runpy import run_path as _run_path
        gate = _run_path('tools/restock_quote_economics/logic.py')['mixed_lot_gate']
        return gate(root, sku, units, now, slot) is True
    except Exception:
        return False
