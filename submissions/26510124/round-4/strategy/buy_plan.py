"""Analyst advice narrows existing financial policy; it never grants a wallet."""
from pathlib import Path
from strategy.reactive import read

INTERVAL = 3600
TTL = 7200
MAX_BUDGET = 150000
REVISION = 8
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
        filling=(valid_units and len(units)<5 and len({u['sku'] for u in units})==len(units)
               and batch.get('enabled') is True and batch.get('mode')=='held-skus' and batch.get('status')=='acquiring'
               and type(data.get('observed_at')) in (int,float)
               and type(batch.get('held_units')) is int and batch['held_units']==len(units)
               and type(batch.get('held_sku_count')) is int and batch['held_sku_count']==len(units)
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


def effective_targets(plan,data):
    """Reprice existing advice, never change the analyst's revenue/demand/grade."""
    if data and data.get('validation_batch',{}).get('enabled') and plan.get('schema')==2:
        return price_targets(plan['targets'],plan['inputs'],pricing_context(data))
    return plan['targets']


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
            live_targets=effective_targets(plan,data)
            if batch['enabled']:context['execution_pricing']=pricing_context(data)
        except (KeyError,TypeError,ValueError,AttributeError,ZeroDivisionError):
            live_targets=plan['targets']  # Missing cost proof cannot enlarge caps.
        context['analyst_plan']['targets']=copy.deepcopy(live_targets)
        for target in context['analyst_plan']['targets']:
            source_ids={s['id'] for s in target['sources']}
            target['direct_request_count']=len({r['conversation'] for r in plan['inputs']
                if r['id'] in source_ids and r['origin']!='forum' and 0<=now-r['at']<=21600})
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
