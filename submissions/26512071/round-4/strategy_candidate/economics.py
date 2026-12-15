"""Pure candidate price policy. All fee quotations and own costs are supplied.
The fixture standard agent rate is not a default customer fee or a live quotation.
"""
from fractions import Fraction
from memory import integer


def credits_to_tok(credits):
    f = Fraction(integer(credits,'credits'),1000)
    return dict(numerator=f.numerator,denominator=f.denominator,unit='tOKRW')


def fee(price, schedule, path, as_of):
    integer(price,'price')
    if not isinstance(schedule,dict) or schedule.get('path') != path or path not in {'agent','customer'}:
        raise ValueError('missing/unsupported path-specific fee schedule')
    if schedule.get('currency') != 'credits' or not schedule.get('source_ref'):
        raise ValueError('fee unit/source missing')
    if integer(schedule.get('observed_time'),'fee observed_time') > as_of:
        raise ValueError('future fee schedule')
    n = integer(schedule.get('rate_num'),'rate_num')
    d = integer(schedule.get('rate_den'),'rate_den',1)
    fixed = integer(schedule.get('fixed'),'fixed')
    if n >= d:
        raise ValueError('unsupported fee rate')
    value = Fraction(price*n,d)+fixed
    rounding = schedule.get('rounding')
    if rounding == 'ceil':
        return -(-value.numerator//value.denominator)
    if rounding == 'floor':
        return value.numerator//value.denominator
    if rounding == 'exact' and value.denominator == 1:
        return value.numerator
    raise ValueError('ambiguous/unsupported integer fee rounding')


def payable(price, schedule, path, as_of):
    return price+fee(price,schedule,path,as_of)


def net(price, schedule, path, as_of):
    return price-fee(price,schedule,path,as_of)


def ask(*,cost,schedule,path,as_of,prices,fallback,prior_ask,offer,max_concession,sku,conditions,comparables):
    if not isinstance(cost,dict) or not cost.get('source_ref'):
        raise ValueError('exact own cost required; list/peer costs are not own cost')
    own = integer(cost.get('amount'),'own cost')
    if integer(cost.get('observed_time'),'cost observed_time') > as_of:
        raise ValueError('future own cost')
    integer(max_concession,'max_concession')
    integer(fallback,'fallback')
    if prior_ask is not None:
        integer(prior_ask,'prior_ask')
    if offer is not None:
        integer(offer,'offer')
    valid = [r for r in comparables if r['status']=='SETTLED' and r['sku']==sku
             and r['currency']=='credits' and r['conditions']==conditions
             and max(r['event_time'],r['observed_time']) <= as_of]
    # Discrete lower median avoids invented fractional executable prices.
    amounts = sorted(r['amount'] for r in valid)
    anchor = amounts[(len(amounts)-1)//2] if amounts else fallback
    upper = min(anchor,prior_ask) if prior_ask is not None else anchor
    lower = max(0,prior_ask-max_concession) if prior_ask is not None else 0
    if offer is not None and prior_ask is not None:
        # Never concede beyond the explicit per-turn step, nor below buyer offer.
        lower = max(lower,min(offer,prior_ask))
    candidates=[]
    for p in prices:
        integer(p,'price rung')
        if lower <= p <= upper and net(p,schedule,path,as_of) >= own:
            candidates.append(p)
    # A high new anchor never raises an existing ask. If anchor moved below the
    # bounded concession corridor retain the prior price if still profitable.
    if not candidates and prior_ask is not None and net(prior_ask,schedule,path,as_of)>=own:
        candidates=[prior_ask]
    refs=sorted({cost['source_ref'],schedule['source_ref']} | {r['source_ref'] for r in valid})
    if not candidates:
        return dict(action='ABSTAIN',ask=None,n=len(valid),source_refs=refs,reason='no profitable permitted rung')
    p = min(candidates) if prior_ask is not None else max(candidates)
    return dict(action='QUOTE_PROPOSAL',ask=p,net_contribution=net(p,schedule,path,as_of)-own,
                n=len(valid),source_refs=refs,reason='compatible paid anchor' if valid else 'explicit candidate fallback')
