"""Run the existing supply protocol and permitted same-window quote retries."""
import json,re

def transact(coin,quote,get,kit,scope,order,cap,clock,pause,end,quote_policy,
             attack,single,state,save,file,observer,root,slot,primary_mixed=False):
    if (root/'close-liquidation.json').is_file():
        import runpy
        close=runpy.run_path('tools/shop_checkout_pricing/logic.py')
        coin=close['l4_guarded_coin'](root,coin)
    if observer and "audit_wrap_quote" in observer:
        quote = observer["audit_wrap_quote"](quote,root,slot,order.get("sku"))
    payment=coin['supply'](quote,get,kit,scope,order,cap,clock,pause)
    try:retry=payment.json().get('wait') if payment.status_code==429 else None
    except ValueError:retry=None
    if type(retry) in (int,float) and 0<=retry<=10 and clock()+retry+19<end and not (scope/'supply-payment.json').is_file():
        pause(retry+0.8)
        payment=coin['supply'](quote,get,kit,scope,order,cap,clock,pause)
    retry_count=quote_policy.get('ATTACK_REQUOTES',5) if attack else (1 if single else 0)
    for attempt in range(retry_count + 1):
        rejected_at=clock()
        pending=(scope/'supply-payment.json').is_file()
        if (primary_mixed is True and primary_rejection(payment)
                or primary_mixed=='primary_ab' and payment.extensions.get('primary_ab_mixed_rejection')):
            return payment
        if order['sku'] in ('Gab7c8b3d','G82c2dc86','G02f9f99c') and payment.status_code == 422:
            eligible_qty = getattr(payment,'extensions',{}).get('r4_egg_economic_requote_qty')
            if type(eligible_qty) is int and 0 < eligible_qty < order['qty']:
                wait = quote_policy['REQUOTE_WAIT']
                if pending or rejected_at + wait >= end - 30:
                    return payment
                pause(wait)
                retried_at=clock()
                if retried_at >= end - 30 or (scope/'supply-payment.json').is_file():
                    return payment
                state['last_quote']=retried_at
                save(file,state)
                smaller={**order,'qty':eligible_qty}
                result=coin['supply'](quote,get,kit,scope,smaller,cap,clock,pause)
                if observer:
                    try:
                        observer['append'](root,slot,'economic_requote',int(clock()),sku=order['sku'],
                                           qty=eligible_qty,previous_qty=order['qty'],attempt=1,
                                           reason='floor_above_market',rejected_at=rejected_at,
                                           retried_at=retried_at,result_status=result.status_code)
                    except OSError: pass
                return result
        if attempt == retry_count:
            break
        retry=(quote_policy['attack_retry'](payment,pending,end,rejected_at,attempt,order['qty'])
               if attack else (quote_policy['retry_reason'](payment,pending,end,rejected_at),order['qty']))
        if not retry or not retry[0]:break
        reason,next_qty=retry
        pause(quote_policy['REQUOTE_WAIT'])
        retried_at=clock()
        if retried_at+19>=end or (scope/'supply-payment.json').is_file():break
        state['last_quote']=retried_at
        save(file,state)
        previous_qty=order['qty']
        if attack:order={**order,'qty':next_qty}
        payment=coin['supply'](quote,get,kit,scope,order,cap,clock,pause)
        if observer:
            try:
                observer['append'](root,slot,'attack_requote' if attack else 'single_requote',int(clock()),
                                   sku=order['sku'],qty=order['qty'],previous_qty=previous_qty,attempt=attempt+1,
                                   reason=reason,rejected_at=rejected_at,retried_at=retried_at,
                                   result_status=payment.status_code)
            except OSError:pass
    return payment

def scoped_pending_cost(scope,sku,cap):
    try:
        row=json.loads((scope/'supply-payment.json').read_bytes())
    except (OSError,ValueError):
        return None
    if (not re.fullmatch(r'G[0-9a-f]{8}',sku) or not isinstance(row,dict)
            or row.get('sku')!=sku or type(row.get('total')) is not int or not 0<row['total']<=cap):
        return None
    return row['total']

def primary_order(ranked, regular, brake):
    if 'primary_remaining_credits' not in brake:
        return ranked,set()
    sizes=dict(regular)
    first=[(r['sku'],sizes[r['sku']]) for r in brake.get('primary_ab',()) if r['qty'] and r['sku'] in sizes]
    primary={sku for sku,_ in first}
    return first+[pair for pair in ranked if pair[0] not in primary],primary

def regular_room(brake, sku, primary, spent):
    key='primary_remaining_credits' if sku in primary else 'remaining_credits'
    return brake[key]-spent

def charge_receipt(root,slot,sku,row,delivered,clock,floor_tool,floor_ctx,floor_report,reserve,
                   is_long,separate_long,long_functions,is_trial,separate,policy,guarantee,
                   ordinary_cap,brake,regular_new,record,charges,key,save):
    if reserve:
        details={**row,'gas':floor_ctx['gas'],'grades':[u.get('grade') for u in delivered.get('units',[])]}
        floor_tool['finish'](root,reserve,int(clock()),details)
        floor_report['actual'].append(details)
        regular_new+=details['gas']
    if is_long:
        separate_long['spent_credits']+=row['total']
        long_functions['remember'](root,key(row),int(clock()))
    elif is_trial:
        record[key(row)]=int(clock());save(charges,record)
        separate['actual_credits']+=row['total']+policy['TRIAL_GAS']
    else:
        if guarantee and row['total']>ordinary_cap:
            brake['stockout_guarantee_actual']=brake.get('stockout_guarantee_actual',0)+row['total']
        else:
            regular_new+=row['total']
        brake['regular_actual']+=row['total']
    return regular_new


def run(args,kit):
    return {'supported':'existing supply transaction attempts and pending-cost validation'}


def primary_rejection(response):
    if response.status_code!=422:
        return False
    if 'primary_mixed_rejection' in response.extensions or response.extensions.get('primary_single_grade')=='C':
        return True
    try:
        body=response.json()
    except ValueError:
        return False
    grades=body.get('grades')
    return (body.get('error')=='stockout_lot_has_no_ab' and grades == ['C'])
