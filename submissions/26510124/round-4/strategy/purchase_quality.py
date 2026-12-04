"""Owner's hard lot admission rules, independent of model evaluation. No market I/O."""
import math

MIN_FOOD_SECONDS = 48 * 60 * 60
QUALITY_CODES = ('quality_invalid_units','quality_grade','quality_kind_unknown',
                 'quality_expiry_unknown','quality_clock_unverified','quality_food_24h','quality_food_48h',
                 'quality_quote_unverified','quality_rebuy_grade','quality_rebuy_price','quality_rebuy_unverified')
RANK = {'A': 3, 'B': 2, 'C': 1}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def check(handoff, now):
    """Inspect actual quoted units; market expiry is never compared to host epoch."""
    try:
        quote = handoff['quote']
        units = quote['response']['units']
        if not isinstance(units, list) or not units or len(units) != quote['qty']:
            return {'status':'rejected','reason':'quality_invalid_units'}
        for unit in units:
            if not isinstance(unit, dict) or unit.get('grade') not in ('A', 'B'):
                return {'status':'rejected','reason':'quality_grade'}
            if unit.get('kind') not in ('food','goods'):
                return {'status':'rejected','reason':'quality_kind_unknown'}
            if unit['kind'] == 'food':
                expires = unit.get('expires_at')
                if not finite(expires) or expires <= 0:
                    return {'status':'rejected','reason':'quality_expiry_unknown'}
                clock = handoff.get('evidence',{}).get('market_clock',{})
                local, market = clock.get('local_at'), clock.get('market_at')
                if (not all(finite(v) for v in (local, market, now))
                        or not 0 <= now-local <= 900 or market < 0):
                    return {'status':'blocked','reason':'quality_clock_unverified'}
                remaining = expires - (market + now-local)
                if remaining <= MIN_FOOD_SECONDS:
                    return {'status':'rejected','reason':'quality_food_48h','remaining_seconds':remaining}
        # Owner's rule, 2026-12-01, eased 2026-12-04: a unit of a product the shop already holds is bought only
        # when the new lot is at least as good a grade as every held unit of it. It no longer has to cost less
        # than the cheapest held unit: in 48 hours that test refused 19 lots, 6 of the 7 with a known selling
        # price would have made about 1,560 each, and it was why no window ever saw a second purchase. The
        # price is judged by the same cap as a first unit. Unknown holdings never pass as "none".
        held = handoff.get('held')
        if held is not None:
            for unit in units:
                same = [h for h in held if h.get('sku') == unit.get('sku')]
                if not same: continue
                if any(h.get('grade') not in RANK or type(h.get('cost')) is not int or h['cost'] <= 0 for h in same) \
                        or type(unit.get('cost')) is not int or unit['cost'] <= 0:
                    return {'status':'blocked','reason':'quality_rebuy_unverified'}
                if RANK[unit['grade']] < max(RANK[h['grade']] for h in same):
                    return {'status':'rejected','reason':'quality_rebuy_grade'}
        return {'status':'accepted','reason':'quality_ab_food_over_48h'}
    except (KeyError, TypeError, AttributeError):
        return {'status':'blocked','reason':'quality_quote_unverified'}


def payment_problem(handoff, request, now):
    """Final capability check, using a parent-owned copy, never subprocess args."""
    report = check(handoff, now)
    if report['status'] != 'accepted': return report['reason']
    try:
        quote = handoff['quote']; pay = quote['response']['pay']
        if (not finite(quote['observed_at']) or not finite(quote['expires_at_local'])
                or not quote['observed_at'] <= now < quote['expires_at_local']):
            return 'quality_quote_expired'
        if (request.get('role') != 'shop' or request.get('to','').lower() != pay['to'].lower()
                or int(request.get('wei',-1)) != int(pay['wei'])
                or request.get('data') != pay['data']):
            return 'quality_payment_quote_mismatch'
    except (KeyError, TypeError, ValueError, AttributeError):
        return 'quality_payment_unverified'
    return None
