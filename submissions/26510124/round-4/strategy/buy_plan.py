"""Analyst advice narrows existing financial policy; it never grants a wallet."""
from pathlib import Path
from strategy.reactive import read

INTERVAL = 3600
TTL = 7200
MAX_BUDGET = 50000
PLAN_UNAVAILABLE = 'Inventory blocked: no current validated Opus plan'
PLAN_TARGET_DENIED = 'Inventory blocked: SKU/quantity outside Opus plan'


def enabled(root):
    return read(Path(root)/'agent.json', {}).get('runtime') == 'four-role-shop-v1'


def valid_plan(root, now):
    plan = read(Path(root)/'.local/buy-plan.json', {})
    try:
        if (plan['schema'] != 1 or not 0 <= now-plan['at'] < TTL
                or plan['expires'] != plan['at']+TTL or not isinstance(plan['id'], str)
                or type(plan['baseline_spent']) is not int or plan['baseline_spent']<0):
            return None
        if (not isinstance(plan.get('baseline_purchases',[]),list)
                or any(not isinstance(k,str) for k in plan.get('baseline_purchases',[]))): return None
        validate(plan['targets'], plan['inputs'], plan['budget'])
        return plan
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def validate(targets, inputs, budget):
    if type(budget) is not int or not 0 <= budget <= MAX_BUDGET:
        raise ValueError('Invalid bounded planning budget')
    if not isinstance(targets, list) or len(targets)>3:
        raise ValueError('At most three small-lot targets')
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
    return [t for t in plan['targets'] if t['sku'] not in consumed]


def constrain(root, context, data, now):
    """Apply to both model context and the execution-time signer budget."""
    if not enabled(root): return context
    plan=valid_plan(root,now)
    context['analyst_plan'] = ({k:plan[k] for k in ('id','at','expires','budget','targets')} if plan
                               else {'status':'waiting_for_valid_opus_plan'})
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
    if quote:
        target=chosen.get(quote.get('sku'))
        cap=min(cap,target['max_total_credits']) if target else 0
    for key in ('max_new_stock_cost_credits','max_supply_total_credits'):
        if key in analysis: analysis[key]=min(analysis[key],cap)
    analysis['max_units_per_run']=min(analysis.get('max_units_per_run',0),1)
    return context


def action_problem(root, name, args, now):
    if not enabled(root) or name not in ('shop_supply_quote','shop_purchase'): return None
    plan=valid_plan(root,now)
    if not plan: return PLAN_UNAVAILABLE
    target=next((t for t in remaining_targets(root,plan) if t['sku']==args.get('sku')),None)
    if not target or args.get('qty',1)!=1:
        return PLAN_TARGET_DENIED
    return None
