from fractions import Fraction

import httpx

HOUR=3600
PRIMARY_AB_C_REJECTIONS={
    'strict_c_rejected','c_exception_requires_exactly_one_mixed','c_exception_evidence_invalid',
    'fish_mixed_profit_unproven','fish_mixed_profit_not_positive','fish_mixed_rollback_or_disabled',
    'egg_mixed_profit_unproven','egg_mixed_profit_not_positive','c_life_below_72h',
    'c_cost_over_70_pct','ab_median_unknown',
}


def primary_ab_mixed_proof(body, data):
    """Use only a complete rejected lot with both A/B and C."""
    token,units,qty=data.get('quote'),data.get('units'),body.get('qty')
    if (not isinstance(token,str) or not token.startswith('q-')
            or type(qty) is not int or qty<2 or not isinstance(units,list) or len(units)!=qty
            or any(not isinstance(u,dict) or u.get('sku',body['sku'])!=body['sku'] for u in units)):
        return None
    grades=[u.get('grade') for u in units]
    unit_ids=[u.get('unit') or u.get('id') for u in units]
    ab=sum(grade in ('A','B') for grade in grades)
    if (not 0<ab<qty or any(g not in ('A','B','C') for g in grades)
            or any(not isinstance(uid,str) or not uid for uid in unit_ids) or len(set(unit_ids))!=qty):
        return None
    return token,ab


def bind(root, post, clock, blocked, reference, fresh, slot, egg_module, fish_set, read, record, night_quote_gate, egg_value, active_stock=()):
    quote_skus={}
    c_stock={}
    for row in active_stock:
        if row.get('status','stock')=='stock' and row.get('grade')=='C' and row.get('sku') and row.get('unit'):
            c_stock.setdefault(row['sku'],{})[row['unit']]=row.get('expires_at')
    def guarded(body):
        if body.get('sku') in blocked:
            return httpx.Response(422,json={'error':'owner_excluded'})
        response=post(body)
        if response.status_code not in (200,402):
            return response
        try:data=response.json()
        except ValueError:return response
        if response.status_code==402 and body.get('sku') and data.get('quote'):
            sku=body['sku']
            supplied=data.get('units')
            identities = tuple(u.get('unit') or u.get('id') for u in supplied
                               if isinstance(u, dict)) if isinstance(supplied, list) else ()
            if (len(identities) == body.get('qty') and all(isinstance(uid, str) and uid for uid in identities)
                    and len(set(identities)) == len(identities)):
                response.extensions['r4_source_units'] = identities
            else:
                identities = ()
            numeric=reference.get('medians',{}).get(sku) if fresh else None
            median=Fraction(numeric) if numeric else None
            turnover=reference.get('c_sell_through_24h',{}).get(sku,{}).get('rate',0) if fresh else 0
            quote_now=clock()
            fish=reference.get('fish_mixed_profit',{}).get(sku) if fresh else None
            fish_enabled=(read(root/'core-fish-lifetime.json',{}).get('hours')==6)
            egg=reference.get('primary_statistics',{}).get(sku) if fresh else None
            grades=[u.get('grade') for u in supplied if isinstance(u,dict)] if isinstance(supplied,list) else []
            c_on_hand=sum(expiry is None or type(expiry) in (int,float) and expiry>quote_now
                          for expiry in c_stock.get(sku,{}).values())
            if 'C' in grades and c_on_hand>=(12 if sku=='G08f8a849' else 5) and not _mixed_lot_accept(root,sku,supplied,quote_now,slot):
                accepted,reason=False,'c_exception_on_hand_limit'
            else:
                accepted,reason=night_quote_gate(sku,supplied,median,quote_now,body.get('qty'),turnover,
                                                fish,fish_enabled,egg,egg_module)
            expected=None
            if sku in fish_set and fish and 'C' in grades:
                try:
                    from runpy import run_path
                    expected=run_path('tools/restock_fish_mixed/logic.py')['fish_expectation'](supplied,fish,quote_now)
                except OSError:
                    pass
            egg_ev=None
            if sku=='Gab7c8b3d' and egg_module is not None and 'C' in grades and len(grades)==len(supplied):
                if all(g in ('A','B','C') for g in grades):
                    egg_ev=egg_value(supplied,egg,quote_now,egg_module)
            audit={'at':int(clock()),'slot':slot,'event':'quote','sku':sku,'qty':body.get('qty'),
                         'accepted':accepted,'reason':reason,'grades':grades,'ab_median':numeric,
                         'c_units':grades.count('C'),'stock_c_at_quote':c_on_hand,'turnover_24h':turnover,
                         'fish_expected_credits':float(expected) if expected is not None else None,
                         'egg_expected_credits':float(egg_ev) if egg_ev is not None else None}
            if accepted and sku in fish_set:
                response.extensions['fish_quote_acceptance_audit']=audit
                record(root,{**audit,'event':'quote_grade_gate','accepted':None})
            else:
                record(root,audit)
            if not accepted:
                if reason=='c_exception_on_hand_limit':
                    extensions={'r4_source_units': identities}
                    if grades == ['C']:
                        extensions['primary_single_grade'] = 'C'
                    if proof:=primary_ab_mixed_proof(body,data):
                        extensions['primary_ab_mixed_rejection']=proof
                        extensions['r4_rejected_units']=tuple(uid for uid, u in zip(identities,supplied) if u.get('grade')=='C')
                    return httpx.Response(422,json={'error':'strict_c_rejected','detail':reason},extensions=extensions)
                response=httpx.Response(422, json={'error':reason},
                                         extensions={'r4_source_units': identities})
                if reason in PRIMARY_AB_C_REJECTIONS and (proof:=primary_ab_mixed_proof(body,data)):
                    if sku == 'G5c96ee78':
                        eligible = sum(u['grade'] in ('A','B') and type(u.get('expires_at')) in (int,float)
                                       and u['expires_at'] >= quote_now + 12*HOUR for u in supplied)
                        if eligible:
                            response.extensions['primary_ab_mixed_rejection'] = (proof[0], eligible)
                    else:
                        response.extensions['primary_ab_mixed_rejection']=proof
                    response.extensions['r4_rejected_units'] = tuple(
                        uid for uid, u in zip(identities, supplied) if u['grade'] == 'C'
                        or (type(u.get('expires_at')) in (int, float) and u['expires_at'] < quote_now + 12*HOUR))
                if grades==['C']:
                    response.extensions['primary_single_grade']='C'
                token=data.get('quote')
                if (reason=='c_exception_requires_exactly_one_mixed' and isinstance(token,str)
                        and token.startswith('q-') and 'C' in grades and len(grades)==body.get('qty')
                        and isinstance(supplied,list) and len(grades)==len(supplied)
                        and all(grade in ('A','B','C') for grade in grades)):
                    response.extensions['primary_mixed_rejection']=(token,sum(g in ('A','B') for g in grades))
                return response
            quote_skus[str(data['quote'])]=sku
        if response.status_code==200 and body.get('tx_hash') and isinstance(data.get('units'),list):
            arrived=[{'unit':u.get('unit') or u.get('id'),'grade':u.get('grade'),
                      'expires_at':u.get('expires_at'),'cost':u.get('cost')} for u in data['units'] if isinstance(u,dict)]
            grades=[u['grade'] for u in arrived]
            sku=data.get('sku') or quote_skus.get(str(body.get('quote')))
            if sku:
                for unit in arrived:
                    if unit['grade']=='C' and unit['unit']:
                        c_stock.setdefault(sku,{})[unit['unit']]=unit['expires_at']
            life=min((u['expires_at']-clock() for u in arrived if type(u.get('expires_at')) in (int,float)),default=None)
            record(root,{'at':int(clock()),'slot':slot,'event':'delivery',
                         'sku':sku,
                         'qty':len(data['units']),'tx_hash':data.get('tx_hash') or body['tx_hash'],
                         'grades':grades,'c_units':grades.count('C'),'units':arrived,
                         'short_fish_lot':sku in fish_set and life is not None and 6*HOUR<=life<12*HOUR,
                         'min_life_seconds':life})
        return response
    return guarded


def run(args,kit):
    return {'supported':'guarded quote and unit-level audit'}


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
