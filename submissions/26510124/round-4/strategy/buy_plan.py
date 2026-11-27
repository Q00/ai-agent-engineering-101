"""Analyst advice narrows existing financial policy; it never grants a wallet."""
from pathlib import Path
from strategy.reactive import read

INTERVAL = 3600
TTL = 7200
MAX_BUDGET = 150000
REVISION = 2
PLAN_UNAVAILABLE = 'Inventory blocked: no current validated Opus plan'
PLAN_TARGET_DENIED = 'Inventory blocked: SKU/quantity outside Opus plan'


def pricing_context(data):
    c={'seller_bps':data['fees']['seller_bps'],'seller_fixed':data['fees']['seller_fixed'],
       'storage_bps':data['rules']['storage_per_day_bps'],
       'gas_credits':(data['money']['gas_reserve_wei']+data['money']['credit_wei']-1)//data['money']['credit_wei']}
    if any(type(v)!=int or v<0 for v in c.values()) or c['seller_bps']>=10000:
        raise ValueError('Verified planning costs required')
    return c


def pricing_cap(pricing, costs):
    price=pricing['expected_sale_price']
    if type(price)!=int or price<=0 or not isinstance(pricing.get('basis'),str) or not pricing['basis'].strip():
        raise ValueError('Expected resale price and basis required')
    # 5% target profit + 5% uncertainty reserve, one day storage, observed gas/fees.
    fee=(price*costs['seller_bps']+9999)//10000+costs['seller_fixed']
    margin=(price*5+99)//100
    net=price-fee-2*margin-costs['gas_credits']
    return max(0, net*10000//(10000+costs['storage_bps']))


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
    if not isinstance(targets, list) or len(targets)>5:
        raise ValueError('At most five small-lot targets')
    seen=set(); total=0
    for target in targets:
        sku=target.get('sku'); cap=target.get('max_total_credits')
        if (not isinstance(sku,str) or sku in seen or target.get('qty')!=1
                or type(target.get('qty')) is not int or type(cap) is not int or cap<=0
                or not isinstance(target.get('reason'),str) or not 1<=len(target['reason'])<=500):
            raise ValueError('Each target needs one unit, a positive all-in cap and reason')
        seen.add(sku); total+=cap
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
        threads={r['conversation'] for r in rows if r['origin']!='forum'}
        for row in rows:
            if not 0<=now-row['at']<=(21600 if len(threads)>=2 else 3600): continue
            result.append({'event_id':row['id'],'sku':target['sku'],'at':row['at'],
                'source':row['source'],'kind':'customer_request','origin':row['origin'],
                'reactive':len(threads)>=2,'request_count':len(threads),'payment_authorized':False})
    return result


def remaining_targets(root, plan):
    path=Path(root)/'state/shop/purchases.json'
    purchases=read(path,{}) if not path.exists() else read(path)
    if not isinstance(purchases,dict): return []
    baseline=set(plan.get('baseline_purchases',[]))
    if not baseline.issubset(purchases): return []  # Never reset consumption after lost history.
    consumed={r.get('sku') for key,r in purchases.items() if key not in baseline and isinstance(r,dict)}
    from strategy.validation_batch import problem,status
    batch=status(root)
    repeat=batch.get('enabled') and batch.get('max_units_per_sku',1)>1
    return [t for t in plan['targets'] if (repeat or t['sku'] not in consumed) and not problem(root,t['sku'])]


def constrain(root, context, data, now):
    """Apply to both model context and the execution-time signer budget."""
    if not enabled(root): return context
    from strategy.validation_batch import status
    batch=status(root)
    context['validation_batch']=batch
    plan=valid_plan(root,now)
    context['analyst_plan'] = ({k:plan[k] for k in ('id','at','expires','budget','targets')} if plan
                               else {'status':'waiting_for_valid_opus_plan'})
    if plan:
        import copy
        context['analyst_plan']['targets']=copy.deepcopy(plan['targets'])
        for target in context['analyst_plan']['targets']:
            source_ids={s['id'] for s in target['sources']}
            target['direct_request_count']=len({r['conversation'] for r in plan['inputs']
                if r['id'] in source_ids and r['origin']!='forum' and 0<=now-r['at']<=21600})
    analysis=context.get('inventory_analysis',{})
    targets=remaining_targets(root,plan) if plan else []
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
    from strategy.validation_batch import problem
    blocked=problem(root,args.get('sku'))
    if blocked:return blocked
    plan=valid_plan(root,now)
    if not plan: return PLAN_UNAVAILABLE
    target=next((t for t in remaining_targets(root,plan) if t['sku']==args.get('sku')),None)
    if not target or args.get('qty',1)!=1:
        return PLAN_TARGET_DENIED
    return None
