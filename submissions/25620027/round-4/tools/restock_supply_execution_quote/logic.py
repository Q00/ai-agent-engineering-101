import json
import os
from tempfile import NamedTemporaryFile

import httpx

SINGLE = {'Gab7c8b3d', 'G0d8316fb', 'G045659e8', 'G82c2dc86'}
GRADE_REJECTIONS = {
    'strict_c_rejected', 'c_exception_requires_exactly_one_mixed', 'c_exception_evidence_invalid',
    'fish_mixed_profit_unproven', 'fish_mixed_profit_not_positive', 'fish_mixed_rollback_or_disabled',
    'egg_mixed_profit_unproven', 'egg_mixed_profit_not_positive',
    'c_life_below_72h', 'c_cost_over_70_pct', 'ab_median_unknown',
    'floor lot has no A/B stock', 'food remaining life below 6 hours',
    'food remaining life below 12 hours', 'stockout_lot_has_no_ab',
}
REQUOTE_WAIT = 10.2
ATTACK_LIMIT = 4
ATTACK_REQUOTES = 5
ATTACK_C = {'strict_c_rejected','stockout_lot_has_no_ab','c_exception_requires_exactly_one_mixed',
            'fish_mixed_profit_unproven','fish_mixed_profit_not_positive','fish_mixed_rollback_or_disabled',
            'egg_mixed_profit_unproven','egg_mixed_profit_not_positive','c_life_below_72h',
            'c_cost_over_70_pct','ab_median_unknown'}


def single_lot(sku, qty, is_trial, is_demand):
    return sku in SINGLE and qty > 0 and not (is_trial or is_demand)


def retry_reason(response, pending, closes_at, now):
    if pending or response.status_code != 422 or now + REQUOTE_WAIT + 19 >= closes_at:
        return None
    try:
        reason = response.json().get('error')
    except (ValueError, AttributeError):
        return None
    return reason if isinstance(reason, str) and reason in GRADE_REJECTIONS else None


def stockout_order(brake, sku, qty, cap, window_room, wallet, debits, lots, gas):
    wanted = any(row['sku']==sku and row.get('stockout_guarantee')
                 for row in brake.get('primary_ab',()))
    if wanted and qty>0 and type(wallet) is int:
        hard=min(window_room,wallet-3800000-debits-(lots+1)*gas)
        if hard>0:
            return 1,hard,True
    return qty,cap,False


def attack_order(brake, sku, qty, cap, window_room, wallet, debits, lots, gas, estimate):
    if not any(r['sku']==sku and r.get('stock_ab')==0 and r.get('qty') for r in brake.get('primary_ab',())):
        return qty,cap,False,False
    limit=next((row.get('supply_max_qty') for row in brake.get('primary_ab',())
                if row.get('sku')==sku and row.get('local_share_minimum') is True),None)
    if type(limit) is int:
        qty=min(qty,max(0,limit))
    if type(wallet) is not int or type(estimate) is not int or estimate<=0 or qty<=0:
        return 0,0,False,True
    hard=min(window_room,wallet-3800000-debits-(lots+1)*gas)
    if hard<=0:
        return 0,0,False,True
    ordinary=min(hard,cap)
    if ordinary>=estimate:
        return min(ATTACK_LIMIT,qty,ordinary//estimate),ordinary,False,True
    return 1,hard,True,True


def attack_retry(response, pending, closes_at, now, attempt, qty):
    reason=retry_reason(response,pending,closes_at,now)
    if attempt>=ATTACK_REQUOTES or reason not in ATTACK_C:
        return None
    return reason,max(1,qty-1)


def supplier_ab_none(body, status, payload, sku, ab_only):
    if not isinstance(payload,dict) or body.get('sku')!=sku or body.get('qty')!=1:
        return False
    if status==422 and sku in SINGLE:
        return payload.get('error') in ('strict_c_rejected','c_exception_requires_exactly_one_mixed')
    units=payload.get('units')
    return (status==402 and ab_only and isinstance(units,list) and len(units)==1
            and isinstance(units[0],dict) and units[0].get('grade')=='C')


MACKEREL = 'G82c2dc86'
SHORT_MARKER = 'mackerel-b-9h.json'
SHORT_STATE = 'mackerel-b-9h-windows.json'


def short_mackerel(root, slot, now, body, units, history):
    if (body.get('sku') != MACKEREL or body.get('qty') != 1 or len(units) != 1
            or units[0].get('grade') != 'B' or units[0].get('sku', MACKEREL) != MACKEREL
            or history is None):
        return False
    unit = units[0]
    uid, expiry = unit.get('unit') or unit.get('id'), unit.get('expires_at')
    if not isinstance(uid, str) or type(expiry) not in (int, float) or not 32400 <= expiry-now < 43200:
        return False
    path = root / SHORT_STATE
    try:
        marker = json.loads((root / SHORT_MARKER).read_bytes())
        if marker.get('enabled') is not True:
            return False
        state = json.loads(path.read_bytes()) if path.is_file() else {'claims': {}}
        claims = state['claims']
        if not isinstance(claims, dict) or state.get('rolled_back'):
            return False
        events, own = history
        own = {own.casefold().rstrip('/')}
        aliases = root / 'competitor-prices.json'
        if aliases.is_file():
            own.update(x.casefold().rstrip('/') for x in json.loads(aliases.read_bytes()).get('own_aliases', [])
                       if isinstance(x, str))
        sold = {}
        expired = {}
        for event in events:
            row = event.get('data', {})
            stamp = event.get('ts')
            if type(stamp) not in (int, float) or str(row.get('shop', '')).casefold().rstrip('/') not in own:
                continue
            if event.get('kind') == 'settle' and row.get('sku') == MACKEREL:
                key = row.get('unit')
                if isinstance(key, str):
                    sold[key] = min(sold.get(key, stamp), stamp)
            if event.get('kind') == 'expire':
                for key in row.get('units', []):
                    if isinstance(key, str):
                        expired[key] = min(expired.get(key, stamp), stamp)
        for known in claims.values():
            key, minimum = known['unit'], known['expires_at']
            stamp = expired.get(key)
            if stamp is not None and stamp >= minimum and sold.get(key, stamp + 1) > stamp:
                state['rolled_back'] = {'at': int(now), 'unit': key, 'expire_at': stamp}
                save_short_state(path, state)
                return False
        if str(slot) in claims or any(claim['unit'] == uid for claim in claims.values()):
            return False
        # The directed supply entry point holds home-stock.lock across this claim and payment.
        claims[str(slot)] = {'unit': uid, 'expires_at': expiry}
        save_short_state(path, state)
        return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def save_short_state(path, state):
    with NamedTemporaryFile(dir=path.parent, prefix='.mackerel-9h-', delete=False) as stream:
        temporary = stream.name
        try:
            stream.write((json.dumps(state) + '\n').encode())
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


def bind(post, observer, root, slot, clock, sku, booking, supply, market, goods, fish, fish_hours, is_floor, floor_tool, payday, discount, brake, is_demand, cap=None, ab_only=False, short_fish_history=None):
    rotation_153=is_demand=='market_scan_153'
    ab_only=rotation_153 or ab_only or any(row.get('sku')==sku and row.get('local_share_minimum') is True
                           and type(row.get('supply_max_qty')) is int for row in brake.get('primary_ab',()))
    def quote(body):
        resp=post(body)
        if rotation_153 and body.get('sku')==sku and resp.status_code==402:
            try:data=resp.json()
            except ValueError:return httpx.Response(422,json={'error':'demand_trial_153_unproved_scope'})
            if not isinstance(data,dict):
                return httpx.Response(422,json={'error':'demand_trial_153_unproved_scope'})
            units=data.get('units')
            if body.get('qty')!=1 or not data.get('quote') or not isinstance(units,list) or len(units)!=1:
                return httpx.Response(422,json={'error':'demand_trial_153_unproved_scope'})
            unit=units[0]
            if not isinstance(unit,dict) or unit.get('grade') not in ('A','B') or unit.get('sku',sku)!=sku:
                return httpx.Response(422,json={'error':'demand_trial_153_unproved_scope'})
        if observer:
            try:observer['observe_response'](root,slot,int(clock()),body,resp.status_code,resp.json())
            except ValueError:pass
        if body.get('sku')==sku and body.get('qty')==1 and resp.status_code in (402,422):
            try:body_of_quote=resp.json()
            except ValueError:body_of_quote={}
            if supplier_ab_none(body,resp.status_code,body_of_quote,sku,ab_only):
                try:
                    with (root/'c-prevention-windows.jsonl').open('a',encoding='utf-8') as file:
                        file.write(json.dumps({'at':int(clock()),'slot':slot,'event':'supplier_ab_none',
                                   'sku':sku,'qty':1,'reason':'supplier_ab_none'})+'\n')
                except OSError:pass
        if ab_only and 'sku' in body and resp.status_code==402 and resp.json().get('quote'):
            units=resp.json().get('units')
            expected=body.get('qty')
            if (type(expected) is not int or not 1<=expected<=ATTACK_LIMIT or not isinstance(units,list)
                    or len(units)!=expected or any(not isinstance(unit,dict) for unit in units)):
                return httpx.Response(422, json={'error':'quote_grade_unknown'},
                                      extensions={'r4_source_units': resp.extensions.get('r4_source_units', ())})
            if any(unit.get('grade') not in ('A','B') for unit in units) and not _mixed_lot_accept(
                    root,sku,units,clock(),slot):
                proof=None
                if expected>=2 and any(u.get('grade') in ('A','B') for u in units):
                    from runpy import run_path
                    evidence=run_path('tools/restock_supply_quote_result/logic.py').get('primary_ab_mixed_proof')
                    proof=evidence(body,resp.json()) if evidence else None
                extensions = {'r4_source_units': resp.extensions.get('r4_source_units', ()),
                              'r4_rejected_units': tuple(u.get('unit') or u.get('id') for u in units if u.get('grade')=='C')}
                if proof:
                    extensions['primary_ab_mixed_rejection'] = proof
                return httpx.Response(422,json={'error':'stockout_lot_has_no_ab','grades':[u.get('grade') for u in units]},
                                      extensions=extensions)
        if booking and sku==supply['TV'] and 'sku' in body and resp.status_code==402:
            if not supply['price_allows'](resp.json(),market):
                return httpx.Response(422,json={'error':'TV grade or margin does not meet reservation'})
        if 'sku' in body and sku not in goods and resp.status_code==402 and 'quote' in resp.json():
            units=resp.json().get('units',[])
            quoted_at=clock()
            hours=fish_hours if is_floor and sku in fish else 12
            expiry_ok=floor_tool["quote_life_ok"](units,quoted_at,hours)
            if not expiry_ok and hours==12 and quoted_at<1797260340:   # C-037 주인 12/14 "어차피 오늘 00시 마감이라 상관없잖아": A·B 식품 기한 하한 = min(12h, 23:59까지+10분), C 단위는 기존 12h 그대로
                need=min(12*3600,1797260340-int(quoted_at)+600)
                ab=[u for u in units if u.get('grade') in ('A','B')];rest=[u for u in units if u.get('grade') not in ('A','B')]
                if ab and all(type(u.get('expires_at')) in (int,float) and u['expires_at']>=quoted_at+need for u in ab) and (not rest or floor_tool["quote_life_ok"](rest,quoted_at,hours)):
                    expiry_ok=True
            if is_floor:
                result_code=floor_tool['lot_decision'](sku,units,body.get('qty'),bool(payday))
                # The upstream quote wrapper already verified egg EV and the mixed-lot shape.
                if (brake.get('egg_ev_enabled') and sku==floor_tool['EGG'] and not payday
                        and any(u.get('grade')=='C' for u in units)):
                    result_code='accepted_ab'
                journal={'at':int(quoted_at),'slot':slot,'sku':sku,'qty':body.get('qty'),
                         'grades':[u.get('grade') for u in units],
                         'grade_gate':result_code,'expiry_ok':expiry_ok,'minimum_hours':hours}
                if sku in fish:
                    journal['units']=[{'grade':u.get('grade'),'cost':u.get('cost'),
                                       'remaining_seconds':int(u['expires_at']-quoted_at)
                                       if type(u.get('expires_at')) in (int,float) else None} for u in units]
                log='core-floor-egg-quotes.jsonl' if sku==floor_tool['EGG'] else 'core-floor-other-quotes.jsonl'
                with (root/log).open('a') as f:
                    f.write(json.dumps(journal,ensure_ascii=False)+'\n')
                if result_code!='accepted_ab':
                    return httpx.Response(422,json={'error':result_code})
            elif payday and sku==floor_tool['EGG'] and (
                    not units or any(u.get('grade') not in ('A','B') for u in units)):
                return httpx.Response(422,json={'error':'floor lot has no A/B stock'})
            if is_demand and not rotation_153 and (len(units)!=2 or any(u.get('grade') not in ('A','B','C') for u in units)
                              or all(u['grade']=='C' for u in units)):
                return httpx.Response(422,json={'error':'demand trial lot has no A/B unit'})
            if not expiry_ok and hours == 12 and short_mackerel(root, slot, quoted_at, body, units, short_fish_history):
                expiry_ok, hours = True, 9
            short_life=f'food remaining life below {hours} hours'
            audit=resp.extensions.get('fish_quote_acceptance_audit')
            if isinstance(audit,dict):
                from runpy import run_path
                run_path('tools/restock_c_prevention/logic.py')['record'](root,{
                    **audit,'accepted':expiry_ok,'reason':None if expiry_ok else short_life,
                    'minimum_hours':hours,'source':'local_execution_quote'})
            if not expiry_ok:
                proof = ()
                if (sku == 'G5c96ee78' and ab_only and not is_floor and not is_demand
                        and not booking and not payday and hours == 12
                        and type(body.get('qty')) is int and 1 < body['qty'] == len(units)):
                    data = resp.json()
                    token = data.get('quote')
                    unit_ids = [unit.get('unit') or unit.get('id') for unit in units]
                    exact_ab_lot = (
                        isinstance(token, str) and token.startswith('q-')
                        and all(isinstance(uid, str) and uid for uid in unit_ids)
                        and len(set(unit_ids)) == len(units)
                        and all(unit.get('sku', sku) == sku and unit.get('grade') in ('A', 'B')
                                and type(unit.get('expires_at')) in (int, float) for unit in units)
                    )
                    if exact_ab_lot:
                        eligible = sum(floor_tool['quote_life_ok']([unit], quoted_at, hours)
                                       for unit in units)
                        if 0 < eligible < len(units):
                            proof = (token, eligible)
                return httpx.Response(422, json={'error': short_life}, extensions=(
                    {'r4_source_units': resp.extensions.get('r4_source_units', ())}
                    | ({'restock_sellable_requote': proof} if proof else {})))
        if discount and type(cap) is int and cap > 0 and 'sku' in body and resp.status_code==402 and resp.json().get('quote'):
            try:discount['remember_supply'](root,sku,resp.json(),slot,clock(),cap,market)
            except (OSError,ValueError,KeyError,TypeError):pass
        return resp
    return quote


def run(args,kit):
    if kit.testing and args.get('op')=='attack_budget':
        return {'result':list(attack_order(*args['case']))}
    if kit.testing and args.get('op')=='attack_grade':
        units=[{'grade':grade} for grade in args['grades']]
        post=lambda body:httpx.Response(402,json={'quote':'isolated','units':units})
        checked=bind(post,None,None,1,lambda:100,'test',None,None,None,{'test'},None,0,False,None,None,None,
                     {},False,ab_only=True)({'sku':'test','qty':args['qty']})
        return {'status':checked.status_code}
    if kit.testing and args.get('op')=='attack_retry':
        response=httpx.Response(422,json={'error':args['reason']})
        return {'next':attack_retry(response,*args['case'])}
    return {'supported':'supply quote validation'}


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
