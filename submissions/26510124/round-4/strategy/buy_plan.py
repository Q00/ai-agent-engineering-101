"""Analyst advice narrows existing financial policy; it never grants a wallet."""
from pathlib import Path
from strategy.reactive import read

INTERVAL = 3600
TTL = 7200
MAX_BUDGET = 150000
REVISION = 13
MAX_TARGETS = 8          # owner, 2026-12-01: five candidates left most of the eight quotes a window unused
MAX_SCARCE_TARGETS = 3   # of those, products tried on residents' needs and thin supply alone
MAX_MARKET_TARGETS = 1   # one more, outside the eight: the market analyst's own pick
PLAN_UNAVAILABLE = 'Inventory blocked: no current validated Opus plan'
PLAN_TARGET_DENIED = 'Inventory blocked: SKU/quantity outside Opus plan'
PROFIT_REJECTION = 'Expected profit below 5 percent after fees and planned storage'
LEGACY_PROFIT_REJECTION = 'Expected profit below 5 percent after fees and one-day storage'


def pricing_context(data):
    c={'seller_bps':data['fees']['seller_bps'],'seller_fixed':data['fees']['seller_fixed'],
       'storage_bps':data['rules']['storage_per_day_bps'],
       'gas_credits':(data['money']['gas_reserve_wei']+data['money']['credit_wei']-1)//data['money']['credit_wei']}
    if any(type(v)!=int or v<0 for v in c.values()) or c['seller_bps']>=10000:
        raise ValueError('Verified planning costs required')
    if data.get('validation_batch',{}).get('enabled'):
        c['profile']='turnover-v1'
        c['min_profit_percent']=5
        batch=data['validation_batch'];proof=data.get('purchase_reconciliation') or data.get('bootstrap') or {}
        units=data.get('units')
        valid_units=isinstance(units,list) and all(
            isinstance(u,dict) and isinstance(u.get('sku'),str) and u['sku'].strip() for u in units)
        filling=(valid_units and batch.get('enabled') is True and batch.get('mode')=='held-skus' and batch.get('status')=='acquiring'
               and type(data.get('observed_at')) in (int,float)
               and type(batch.get('held_units')) is int and batch['held_units']==len(units)
               and type(batch.get('held_sku_count')) is int and batch['held_sku_count']==len({u['sku'] for u in units})
               and proof.get('checked_at')==data.get('observed_at')
               and data['money'].get('pending_outgoing_wei')==0 and data.get('errors')==[]
               and data.get('service',{}).get('unresolved')==[])
        c['holding_seconds']=21600 if filling else 86400
        c['sale_reference']='recent-v1'
        # Cash reserve remains untouched. Only independently reconciled one-unit
        # receipts may lower the forecast expense, at the CURRENT gas price.
        proof=data.get('purchase_reconciliation',{})
        samples=proof.get('single_unit_purchase_gas_units',[])
        gas=data.get('gas_calculation',{})
        price,bound=gas.get('gas_price_wei'),gas.get('gas_limit_bound')
        if (proof.get('checked_at')==data.get('observed_at') and samples
                and type(price)==int and price>0 and type(bound)==int and bound>=21000
                and price*bound==data['money']['gas_reserve_wei']
                and all(type(v)==int and 21000<=v<=bound for v in samples)):
            units=(max(samples)*12+9)//10
            scale=data['money']['credit_wei']
            c['gas_credits']=min(c['gas_credits'],(units*price+scale-1)//scale)
    return c


def demand_count(plan, target, now):
    """People behind a target within six hours: customers who asked this shop, plus town residents only
    when the plan recorded that few other shops stock the product (target['scarcity']).

    The evaluator's no-recent-sale path needs two. A forum post never counts, and a resident's thought
    counts only under the scarcity rule: it is a need, not a request made to this shop.
    """
    ids={s['id'] for s in target['sources']}
    rows=[r for r in plan['inputs'] if r['id'] in ids and 0<=now-r['at']<=21600]
    direct={r['conversation'] for r in rows if r['origin'] not in ('forum','town','market')}
    fresh={r['conversation'] for r in rows if r['origin']=='town'}
    town=town_backers(target,plan['inputs'])&fresh
    return len(direct)+(len(town) if scarcity_problem(target,plan['inputs']) is None and 'scarcity' in target else 0)


# Words that sit in many product names and in ordinary speech. The 2026-12-01 rehearsal matched eleven
# residents to a pollack stew through "오늘은" alone; a resident counts only when the cited words name the product.
COMMON_WORDS=frozenset(('오늘','오늘은','아침','저녁','신선','간편','대용량','가정용','국내산','국산','프리미엄','하루','매일','바로',
    '한줌','모둠','구이','특수','소량','세트','선물','무료','정품','공식','본사','당일','실온','보관','상온','냉장','냉동','용품','기타','식품','가공','즉석',
    '오래','시장','살림','가족','점심','직장인','화요일','구수한','맑은','귀여운','캐릭터','간식','건강','필요','생각','마지막'))


def names_product(excerpt, product):
    """True when the resident's cited words contain a distinctive word of the product name or its category."""
    import re
    # The product's own name only: a category leaf such as "우유/두유" tied soy-milk cases to people who said milk.
    words=set(re.findall(r'[가-힣A-Za-z]{2,}',str(product.get('name',''))))-COMMON_WORDS
    return any(word in excerpt for word in words)


def scarce_candidates(inputs, town, limit=20):
    """Shortlist for the strategist: products several residents may mean and few shops hold.

    Word matching only, so it over-includes; the strategist must still judge each one, and a target counts
    only through annotate_scarcity. Bounded by list price so an untested product is a small bet.
    """
    from town_watch import scarce,supply_of,MIN_RESIDENTS,SCARCE_MAX_LIST
    if not town: return []
    backers={};product={}
    for row in inputs:
        if row['origin']!='town': continue
        for candidate in row['candidates']:
            price=candidate.get('list_price')
            if type(price)!=int or not 0<price<=SCARCE_MAX_LIST or not names_product(row['text'],candidate): continue
            backers.setdefault(candidate['sku'],[]).append(row['id']);product[candidate['sku']]=candidate
    rows=[]
    for sku,ids in backers.items():
        if len(ids)<MIN_RESIDENTS or not scarce(town,sku): continue
        units,shops=supply_of(town,sku)
        rows.append({'sku':sku,'name':product[sku]['name'],'list_price':product[sku]['list_price'],'kind':product[sku].get('kind'),
                     'resident_source_ids':ids[:8],'other_shops_units':units,'other_shops':shops})
    return sorted(rows,key=lambda r:(-len(r['resident_source_ids']),r['list_price'],r['sku']))[:limit]


def town_backers(target, inputs):
    """Residents whose cited words name this product."""
    people=set()
    for source in target.get('sources',[]):
        row=next((r for r in inputs if r['id']==source.get('id') and r['origin']=='town'),None)
        product=next((c for c in (row or {}).get('candidates',[]) if c['sku']==target['sku']),None)
        if row and product and isinstance(source.get('excerpt'),str) and names_product(source['excerpt'],product):
            people.add(row['conversation'])
    return people


def scarcity_problem(target, inputs):
    """None when a target carries no scarcity claim or a well-formed one; otherwise why it is refused."""
    if 'scarcity' not in target: return None
    from town_watch import SCARCE_SHOPS,SCARCE_UNITS,MIN_RESIDENTS,SCARCE_PRICE_PERCENT
    claim=target['scarcity']
    try:
        if (not isinstance(claim,dict) or any(type(claim[k]) is not int for k in ('residents','market_units','market_shops'))
                or type(claim['observed_at']) not in (int,float)
                or claim['residents']<MIN_RESIDENTS or not 0<=claim['market_shops']<=SCARCE_SHOPS
                or not 0<=claim['market_units']<=SCARCE_UNITS): return 'Scarcity claim outside the owner limits'
        if len(town_backers(target,inputs))!=claim['residents']: return 'Scarcity claim does not match its town sources'
        lists=[c['list_price'] for r in inputs for c in r['candidates'] if c['sku']==target['sku'] and type(c.get('list_price'))==int and c['list_price']>0]
        from town_watch import SCARCE_MAX_LIST
        if not lists or min(lists)>SCARCE_MAX_LIST or target['pricing']['expected_sale_price']>min(lists)*SCARCE_PRICE_PERCENT//100:
            return 'Scarce target priced above the conservative share of list price'
    except (KeyError,TypeError): return 'Scarcity claim unreadable'
    return None


def annotate_scarcity(targets, inputs, town):
    """Harness-side: record which targets rest on town residents and thin market supply, and cap their price.

    Any scarcity the model wrote is discarded first. A target with two customers of our own, or with neither
    enough residents nor thin supply, is left as it was and keeps needing a recent sale or direct requests.
    """
    from town_watch import scarce,supply_of,MIN_RESIDENTS,SCARCE_PRICE_PERCENT,SCARCE_MAX_LIST
    for target in targets:
        target.pop('scarcity',None)
        ids={s['id'] for s in target.get('sources',[])}
        rows=[r for r in inputs if r['id'] in ids]
        direct={r['conversation'] for r in rows if r['origin'] not in ('forum','town','market')}
        residents=town_backers(target,inputs)
        if len(direct)>=2 or len(residents)<MIN_RESIDENTS or not town or not scarce(town,target['sku']): continue
        lists=[c['list_price'] for r in inputs for c in r['candidates'] if c['sku']==target['sku'] and type(c.get('list_price'))==int and c['list_price']>0]
        pricing=target.get('pricing')
        if not lists or not isinstance(pricing,dict) or type(pricing.get('expected_sale_price'))!=int: continue
        if min(lists)>SCARCE_MAX_LIST: continue
        units,shops=supply_of(town,target['sku'])
        pricing['expected_sale_price']=min(pricing['expected_sale_price'],min(lists)*SCARCE_PRICE_PERCENT//100)
        target['scarcity']={'residents':len(residents),'market_units':units,'market_shops':shops,'observed_at':town['at'],
                            'price_rule':f'at most {SCARCE_PRICE_PERCENT}% of list price: no recent sale to price from'}
    # Untested products are capped. Beyond the cap a scarce target is dropped from the plan, not kept without
    # its basis: with no sale on record and no customers of our own it could not be bought anyway.
    kept=[];scarce_count=0
    for target in targets:
        if 'scarcity' in target:
            scarce_count+=1
            if scarce_count>MAX_SCARCE_TARGETS: continue
        kept.append(target)
    return kept


def market_pick(advice, targets, inputs, costs, budget, source):
    """One purchase candidate from the market analyst, added beside the strategist's own (never among them).

    Takes the first advised product the plan does not already hold as a target and that fits what is left of
    the budget. Returns (target, input row) or (None, None). The price and grade were read off the ledger by
    the harness when the advice was accepted; it counts as nobody's request (see demand_count).
    """
    taken={t['sku'] for t in targets};spent=sum(t['max_total_credits'] for t in targets)
    for row in advice:
        if row['sku'] in taken: continue
        source_row={'id':'market:'+row['sku'],'conversation':'market:'+row['sku'],'at':row['at'],'text':row['reason'],
            'source':source,'origin':'market','identity_verified':False,
            'candidates':[{k:row[k] for k in ('sku','name','kind','category','list_price') if row.get(k) is not None}]}
        target={'sku':row['sku'],'qty':1,'min_grade':row['min_grade'],'reason':row['reason'],'market_pick':True,
            'pricing':{'expected_sale_price':row['expected_sale_price'],
                       'basis':f"market analyst: lower median of {row['sales_6h']} grade-{row['min_grade']} sales in six market hours"},
            'sources':[{'id':source_row['id'],'excerpt':row['reason']}]}
        try: priced=price_targets([target],[source_row],costs)[0]
        except (KeyError,TypeError,ValueError): continue
        if priced['max_total_credits']<=0 or spent+priced['max_total_credits']>budget: continue
        return priced,source_row
    return None,None


def pricing_cap(pricing, costs):
    price=pricing['expected_sale_price']
    if type(price)!=int or price<=0 or not isinstance(pricing.get('basis'),str) or not pricing['basis'].strip():
        raise ValueError('Expected resale price and basis required')
    if (costs.get('profile') not in (None,'turnover-v1') or
            costs.get('sale_reference') not in (None,'recent-v1') or
            any(type(costs[k])!=int or costs[k]<0 for k in ('seller_bps','seller_fixed','storage_bps','gas_credits'))
            or costs['seller_bps']>=10000):raise ValueError('Invalid planning costs')
    # Old advice remains readable with its original 1% assumption; effective_targets
    # always reprices live execution at 5% with the currently verified holding horizon.
    percent=costs.get('min_profit_percent',1)
    if type(percent)!=int or not 1<=percent<=100:raise ValueError('Invalid profit percent')
    horizon=costs.get('holding_seconds',86400)
    if type(horizon)!=int or horizon not in (21600,86400):raise ValueError('Invalid holding horizon')
    if costs.get('profile')!='turnover-v1' and horizon!=86400:raise ValueError('Legacy holding horizon')
    fee=(price*costs['seller_bps']+9999)//10000+costs['seller_fixed']
    margin=(price*percent+99)//100 if costs.get('profile')=='turnover-v1' else 2*((price*5+99)//100)
    net=price-fee-margin-costs['gas_credits']
    return max(0, net*864000000//(864000000+costs['storage_bps']*horizon))


def price_targets(targets, inputs, costs):
    result=[]
    if not isinstance(targets,list): raise ValueError('Expected target list')
    for target in targets:
        target=dict(target);pricing=target.get('pricing')
        if not isinstance(pricing,dict): raise ValueError('Pricing rationale required')
        if target.get('min_grade') not in ('A','B','C'): raise ValueError('Explicit minimum grade required')
        products=[c for r in inputs for c in r['candidates'] if c['sku']==target['sku']]
        ceilings=[c['list_price'] for c in products if type(c.get('list_price'))==int and c['list_price']>0]
        if not ceilings or pricing['expected_sale_price']>min(ceilings):
            raise ValueError('Resale estimate cannot exceed verified catalog reference')
        target['max_total_credits']=pricing_cap(pricing,costs)
        result.append(target)
    return result


def normalize_sources(targets, inputs):
    """Validate every excerpt first; two valid excerpts from one source count once."""
    from copy import deepcopy
    result=deepcopy(targets)
    if not isinstance(result,list):raise ValueError('Expected target list')
    for target in result:
        sources=target.get('sources')
        if not isinstance(sources,list) or not 1<=len(sources)<=8:raise ValueError('Invalid sources')
        unique={}
        for source in sources:
            row=next((r for r in inputs if r['id']==source.get('id')),None)
            excerpt=source.get('excerpt')
            if (not row or not isinstance(excerpt,str) or len(excerpt)<2 or excerpt not in row['text']
                    or target['sku'] not in {c['sku'] for c in row['candidates']}):
                raise ValueError('Unknown source, SKU or invented excerpt')
            unique.setdefault(row['id'],source)
        target['sources']=list(unique.values())
    return result


def enabled(root):
    return read(Path(root)/'agent.json', {}).get('runtime') == 'four-role-shop-v1'


def valid_plan(root, now):
    plan = read(Path(root)/'.local/buy-plan.json', {})
    try:
        if (plan['schema'] not in (1, 2) or not 0 <= now-plan['at'] < TTL
                or plan['expires'] != plan['at']+TTL or not isinstance(plan['id'], str)
                or type(plan['baseline_spent']) is not int or plan['baseline_spent']<0):
            return None
        if (not isinstance(plan.get('baseline_purchases',[]),list)
                or any(not isinstance(k,str) for k in plan.get('baseline_purchases',[]))): return None
        validate(plan['targets'], plan['inputs'], plan['budget'])
        if plan['schema']==2:
            priced=price_targets(plan['targets'],plan['inputs'],plan['pricing_context'])
            if any(a['max_total_credits']!=b['max_total_credits'] for a,b in zip(priced,plan['targets'])):return None
        return plan
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def validate(targets, inputs, budget):
    if type(budget) is not int or not 0 <= budget <= MAX_BUDGET:
        raise ValueError('Invalid bounded planning budget')
    if not isinstance(targets, list): raise ValueError('Expected target list')
    picks=[t for t in targets if isinstance(t,dict) and t.get('market_pick') is True]
    if len(targets)-len(picks)>MAX_TARGETS or len(picks)>MAX_MARKET_TARGETS:
        raise ValueError('At most eight small-lot targets and one market-analyst pick')
    for pick in picks:
        rows=[r for r in inputs if r['id'] in {s.get('id') for s in pick.get('sources',[]) if isinstance(s,dict)}]
        if not rows or any(r['origin']!='market' for r in rows) or 'scarcity' in pick:
            raise ValueError('A market-analyst pick rests on market-analyst advice only')
    if sum('scarcity' in t for t in targets if isinstance(t,dict))>MAX_SCARCE_TARGETS:
        raise ValueError('At most three targets may rest on town scarcity')
    seen=set(); total=0
    for target in targets:
        sku=target.get('sku'); cap=target.get('max_total_credits')
        if (not isinstance(sku,str) or sku in seen or target.get('qty')!=1
                or type(target.get('qty')) is not int or type(cap) is not int or cap<=0
                or not isinstance(target.get('reason'),str) or not 1<=len(target['reason'])<=500):
            raise ValueError('Each target needs one unit, a positive all-in cap and reason')
        seen.add(sku); total+=cap
        problem=scarcity_problem(target,inputs)
        if problem: raise ValueError(problem)
        sources=target.get('sources')
        if not isinstance(sources,list) or not 1<=len(sources)<=8:
            raise ValueError('Targets require actual inquiry/forum excerpts')
        source_ids=set()
        for source in sources:
            row=next((r for r in inputs if r['id']==source.get('id')),None)
            excerpt=source.get('excerpt')
            if (not row or row['id'] in source_ids or not isinstance(excerpt,str)
                    or len(excerpt)<2 or excerpt not in row['text']
                    or sku not in {c['sku'] for c in row['candidates']}):
                raise ValueError('Unknown source, SKU or invented excerpt')
            source_ids.add(row['id'])
    if total>budget: raise ValueError('Plan exceeds cumulative all-in planning budget')


def signals(root, now):
    plan=valid_plan(root,now)
    if not plan: return []
    result=[]
    for target in plan['targets']:
        rows=[r for r in plan['inputs'] if r['id'] in {s['id'] for s in target['sources']}]
        threads={r['conversation'] for r in rows if r['origin'] not in ('forum','town','market')}
        for row in rows:
            if not 0<=now-row['at']<=(21600 if len(threads)>=2 else 3600): continue
            result.append({'event_id':row['id'],'sku':target['sku'],'at':row['at'],
                'source':row['source'],'kind':'customer_request','origin':row['origin'],
                'reactive':len(threads)>=2,'request_count':len(threads),'payment_authorized':False})
    return result


def remaining_targets(root, plan, data=None, batch=None):
    path=Path(root)/'state/shop/purchases.json'
    purchases=read(path,{}) if not path.exists() else read(path)
    if not isinstance(purchases,dict): return []
    baseline=set(plan.get('baseline_purchases',[]))
    if not baseline.issubset(purchases): return []  # Never reset consumption after lost history.
    consumed={r.get('sku') for key,r in purchases.items() if key not in baseline and isinstance(r,dict)}
    from strategy.validation_batch import eligible,status
    batch=status(root,data) if batch is None else batch
    repeat=batch.get('enabled') and (batch.get('mode')=='held-skus' or batch.get('max_units_per_sku',1)>1)
    return [t for t in plan['targets'] if (repeat or t['sku'] not in consumed) and eligible(batch,t['sku'])]

RANKS={'A':3,'B':2,'C':1}


def ladder_rule(data):
    """The owner's price ladder when it is in force for this data (strategy/price_ladder.py), else None."""
    if not isinstance((data or {}).get('price_ladder'),dict):return None
    from strategy.price_ladder import rule
    from strategy.runtime import policy
    return rule(policy()['shop'])


def lifted(target, product, data, grade=None, reference=None, own=None):
    """A target priced at what the shelf will really ask, when that is above the analyst's cautious estimate.

    2026-12-03, owner's decision. In twelve hours 34 of 53 supply quotes were refused as over the cap while every
    unit we did buy sold in a median of 36 minutes. The cap came from an estimate set "below the lowest recent
    sale" (eggs 7,200) although the shelf now opens B-grade food at the ladder level (eggs 7,998). Thirteen of the
    refused lots were A grade, judged by the B-grade estimate.
    - a B-grade food target: at least list price x the product's ladder level;
    - a lot quoted at A grade: at least what A-grade units of it recently sold for (reference).
    - any quoted lot (2026-12-04): at least what this shop itself was paid for that product and grade (own,
      the median of three or more of its sales in 48 hours; strategy/sale_reference.own_reference).
    Never above list price. Targets resting on town scarcity keep their own 60% rule.
    """
    row=ladder_rule(data);listing=product.get('list_price');pricing=target['pricing'];price=pricing['expected_sale_price']
    if row is None or type(listing)!=int or listing<=0 or 'scarcity' in target:return target
    new=price;why=None
    if grade=='A' and target.get('min_grade') in ('B','C') and type(reference)==int and reference>0:
        new=max(price,min(reference,listing));why='recent A-grade sales'
    elif grade in (None,'B') and target.get('min_grade')=='B' and 'B' in row['grades'] and product.get('kind') in row['kinds']:
        percent=(data['price_ladder'].get(target['sku']+':B') or {}).get('percent',row['base_percent'])
        if type(percent)!=int:percent=row['base_percent']
        percent=max(row['min_percent'],min(row['top_percent'],percent))
        new=max(price,min(listing,(listing*percent+99)//100));why='price ladder %d%%'%percent
    if (type(own)==int and own>0 and grade in RANKS and target.get('min_grade') in RANKS
            and RANKS[grade]>=RANKS[target['min_grade']] and min(own,listing)>new):
        new=min(own,listing);why='own sales at grade '+grade
    if new==price:return target
    return dict(target,pricing=dict(pricing,expected_sale_price=new,analyst_expected_sale_price=pricing.get('analyst_expected_sale_price',price),lifted_by=why))


def products_of(plan):
    return {c['sku']:c for r in plan['inputs'] for c in r['candidates']}


def effective_targets(plan,data):
    """Reprice existing advice with live costs; lift a B-grade food estimate to the owner's shelf price."""
    if data and data.get('validation_batch',{}).get('enabled') and plan.get('schema')==2:
        costs=pricing_context(data);products=products_of(plan);result=[]
        for target in price_targets(plan['targets'],plan['inputs'],costs):
            new=lifted(target,products.get(target['sku'],{}),data)
            if new is not target:new['max_total_credits']=pricing_cap(new['pricing'],costs)
            result.append(new)
        return result
    return plan['targets']


def quote_targets(root, plan, data, quote, now):
    """effective_targets, and the quoted SKU priced by its quoted grade: recent A-grade sales for an A lot,
    and for any A or B lot what this shop itself was paid for that grade.

    The grade is known only once a lot is quoted. Used by the model context (constrain) and by the independent
    check of the evaluator's basis (shop_flow), so both judge the same lot by the same numbers.
    """
    targets=effective_targets(plan,data)
    try:
        if ladder_rule(data) is None or not data.get('validation_batch',{}).get('enabled') or plan.get('schema')!=2:return targets
        units=quote['response']['units'];grade=units[0].get('grade')
        if len(units)!=1 or grade not in ('A','B') or units[0].get('sku')!=quote['sku']:return targets
        from strategy.sale_reference import recent_reference, own_reference
        raw=read(Path(root)/'state/shop/evidence_raw.json')
        reference=recent_reference(raw,quote['sku'],'A',now)['actual_sale_price'] if grade=='A' else None
        own=own_reference(root,raw,quote['sku'],grade,now)
        costs=pricing_context(data);products=products_of(plan);result=[]
        for target in targets:
            if target['sku']==quote['sku']:
                new=lifted(target,products.get(target['sku'],{}),data,grade,reference,own)
                if new is not target:new['max_total_credits']=pricing_cap(new['pricing'],costs);target=new
            result.append(target)
        return result
    except (KeyError,TypeError,ValueError,AttributeError,IndexError,OSError):
        return targets


def constrain(root, context, data, now):
    """Apply to both model context and the execution-time signer budget."""
    if not enabled(root): return context
    from strategy.validation_batch import status
    batch=status(root,data,now)
    context['validation_batch']=batch
    plan=valid_plan(root,now)
    context['analyst_plan'] = ({k:plan[k] for k in ('id','at','expires','budget','targets')} if plan
                               else {'status':'waiting_for_valid_opus_plan'})
    if plan:
        import copy
        try:
            live_targets=quote_targets(root,plan,data,context.get('purchase_handoff',{}).get('quote') or {},now)
            if batch['enabled']:context['execution_pricing']=pricing_context(data)
        except (KeyError,TypeError,ValueError,AttributeError,ZeroDivisionError):
            live_targets=plan['targets']  # Missing cost proof cannot enlarge caps.
        context['analyst_plan']['targets']=copy.deepcopy(live_targets)
        for target in context['analyst_plan']['targets']:
            # The evaluator reads this as "people behind the target"; see demand_count for what may count.
            target['direct_request_count']=demand_count(plan,target,now)
    analysis=context.get('inventory_analysis',{})
    targets=remaining_targets(root,dict(plan,targets=live_targets),data,batch) if plan else []
    chosen={t['sku']:t for t in targets}
    try:
        spent=(data or {})['launch']['spent_credits']
        if spent<plan['baseline_spent']: raise ValueError('Purchase history regressed')
        remaining=max(0,plan['budget']-(spent-plan['baseline_spent']))
    except (KeyError,TypeError,ValueError): remaining=0
    by_sku={c['sku']:c for c in context.get('quote_candidates',[])}
    context['quote_candidates']=[by_sku[t['sku']] for t in targets if t['sku'] in by_sku]
    for row in analysis.get('targets',[]):
        row['needed']=min(row.get('needed',0),1) if row['sku'] in chosen else 0
    quote=context.get('purchase_handoff',{}).get('quote')
    cap=remaining
    if batch['enabled'] and batch['status']!='acquiring':cap=0
    if quote:
        target=chosen.get(quote.get('sku'))
        cap=min(cap,target['max_total_credits']) if target else 0
        if target and batch['enabled']:
            # The model-forged evaluator may accept a 1% margin. Independently
            # cap payment at 5% using its SAME-QUOTE resale reference, so a lower
            # actual market reference cannot slip through an optimistic plan cap.
            basis=data.get('catalog',{}).get(quote.get('sku'),{}).get('estimate_basis',{})
            if basis.get('quote') and basis['quote']==quote.get('response',{}).get('quote'):
                try:
                    reference=basis['reference_price']
                    if type(reference)!=int or reference<=0:raise ValueError('Invalid reference')
                    price=min(reference,target['pricing']['expected_sale_price'])
                    profit_cap=pricing_cap({'expected_sale_price':price,'basis':'same-quote evaluation'},pricing_context(data))
                    cap=min(cap,profit_cap)
                    total=quote.get('response',{}).get('total')
                    context['purchase_profit_check']={'quote':basis['quote'],'max_total_credits':profit_cap,
                        'reference_price':price,'min_profit_percent':5,
                        'status':'rejected' if type(total)==int and total>profit_cap else 'within_cap',
                        'reason':PROFIT_REJECTION}
                except (KeyError,TypeError,ValueError,ZeroDivisionError):cap=0
        if target and (target.get('min_grade') or batch['enabled']):
            units=quote.get('response',{}).get('units',[])
            minimum=target.get('min_grade','C')
            if batch['enabled'] and minimum=='C':minimum='B'
            if not units or any(u.get('grade') not in ('A','B','C') or
                    'ABC'.index(u['grade'])>'ABC'.index(minimum) for u in units): cap=0
    for key in ('max_new_stock_cost_credits','max_supply_total_credits'):
        if key in analysis: analysis[key]=min(analysis[key],cap)
    analysis['max_units_per_run']=min(analysis.get('max_units_per_run',0),1)
    if batch['enabled']:
        analysis['max_units_per_run']=min(analysis['max_units_per_run'],batch['remaining_units'])
    return context


def action_problem(root, name, args, now):
    if not enabled(root) or name not in ('shop_supply_quote','shop_purchase'): return None
    from strategy.validation_batch import problem,status
    batch=status(root,now=now)
    blocked=problem(root,args.get('sku'),batch=batch)
    if blocked:return blocked
    plan=valid_plan(root,now)
    if not plan: return PLAN_UNAVAILABLE
    target=next((t for t in remaining_targets(root,plan,batch=batch) if t['sku']==args.get('sku')),None)
    if not target or args.get('qty',1)!=1:
        return PLAN_TARGET_DENIED
    return None
