import json
import httpx

VEGETABLES=('G35745411','Gdd41552f','G36ca7485','G1f5bc355')
HOUR=3600
WINDOW=24*HOUR
SIGNAL='approved_veg_ab'


def cohort_failure(case,now):
    bought=case.get('bought_at')
    if case.get('signal')!=SIGNAL or type(bought) is not int or now<bought+6*HOUR:
        return False
    qty=case.get('qty')
    sold, expired=case.get('sold'),case.get('expired')
    if type(qty) is not int or qty<=0 or type(sold) is not int or type(expired) is not int:
        return True
    return sold*5<qty*4 or expired*20>=qty


def active(root,now):
    try:start=json.loads((root/'vegetable-ab-trial.json').read_bytes()).get('starts_at')
    except (OSError,ValueError,AttributeError):return False
    return type(start) is int and start<=now<start+WINDOW


def plan(root,ctx,live,trial,options,now):
    if (not active(root,now) or ctx['separate']['remaining']<=ctx['policy']['TRIAL_GAS'] or
            ctx['brake']['remaining_credits']<=ctx['policy']['TRIAL_GAS'] or
            (ctx['floor_ctx'] or {}).get('wallet',0)<=trial['WALLET_MIN']+ctx['policy']['TRIAL_GAS']):
        return {}
    start=trial['read'](root/'vegetable-ab-trial.json',{})['starts_at']
    cases=trial['read'](root/'demand-trials.json',{})
    slots=trial['room'](cases,now)
    pending={case['sku'] for case in cases.values() if case.get('status')=='pending'}
    paused={case['sku'] for case in cases.values()
            if case.get('bought_at',0)>=start and cohort_failure(case,now)}
    eligible={row['sku'] for row in ctx['catalog'] if row.get('kind')=='food'}
    ordered={sku for lane in ('plan','confirmed','floor','regular','trial') for sku,_ in ctx[lane]}
    in_stock={u['sku'] for u in live
              if u.get('status','stock')=='stock' and u.get('grade') in ('A','B') and (u.get('expires_at') or 0)>now}
    sales={}
    for row in ctx['public']:
        if row.get('kind')=='settle' and row.get('round')==4 and now-6*HOUR<=row.get('ts',0)<=now:
            sku=(row.get('data') or {}).get('sku')
            if sku in VEGETABLES:sales[sku]=sales.get(sku,0)+1
    excluded=pending|paused|ordered|in_stock
    result={}
    for sku in VEGETABLES:
        if sku not in eligible or sku in excluded:
            continue
        if sku not in options and len(set(options)|set(result))>=slots:
            continue
        result[sku]={'sku':sku,'qty':2,'signal':SIGNAL,'keyword':'','distinct_conversations':0,
                     'market_sales_6h':sales.get(sku,0)}
    return result


def quote(post,approved):
    def guarded(body):
        response=post(body)
        sku=body.get('sku')
        if sku not in approved or response.status_code!=402:
            return response
        try:
            result=response.json()
            units=result.get('units')
        except (ValueError,AttributeError):
            units=None
        qty=body.get('qty')
        if (type(qty) is not int or qty not in (1,2) or not isinstance(units,list)
                or len(units)!=qty or any(not isinstance(u,dict) or u.get('grade') not in ('A','B') for u in units)):
            return httpx.Response(422,json={'error':'vegetable_trial_ab_only'})
        return response
    return guarded


def run(args,kit):
    return {'mode':'approved A/B vegetable lots','skus':list(VEGETABLES)}
