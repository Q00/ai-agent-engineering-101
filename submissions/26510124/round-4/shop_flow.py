"""Bounded next-step coordination. Market tools and decisions remain model-authored.

No network, signer, payment implementation or generated tool installation here.
The ordinary role-toolbox gates revalidate every returned action at execution time.
"""
from copy import deepcopy
import json
import math
import time
from pathlib import Path

from purchase_repair import save, PurchaseRepair


GUIDE = '''Current execution contract overrides historical notes about these implementation details:
Repeated direct customer inquiries rank before fixed food preferences. Choose the provided next
quote candidate at the next supply window; uncertainty, real losses and all-in budget gates remain.
Do not wait for the operations role to approve this authorized one-unit demand pilot.
RoleToolbox.call holds the shared execution lock throughout the generated tool call, including signing.
Before checkout, current_product checks fresh grade and normalized food expiry; checkout_policy_problem
checks the owned available unit, SKU, fee-adjusted price floor, grade claim and warranty. These checks
are outside generated logic and need not be duplicated inside it to make the existing tool usable.
An approved checkout is locally tested, NOT a completed sale. Only offer it for a real customer's
matching request and currently verified stock/terms. Preserve any actual uncertain reservation/payment.
Current reservations are not available stock, even when public inventory still lists them. Never delete
or expire a signed reservation locally. The harness validates saved signatures, complete ledger, stock,
wallet and attempts to distinguish a reserved unpaid unit from a settled one. This preserves raw records;
an old reservations.json 'reserved' label alone does not override the current derived settlement state.
The exact old reader error about reservations.json is resolved ONLY when this full proof passes.
Other payment/refund/chain errors still require reconciliation. Sell only units in calculated_terms.
opening_price is optional, not a missing authorization. Choose a truthful integer price at or above
calculated_terms.price_floor; never invent a mandatory opening-price gate or waive the floor.
quote_candidates are UNPRICED demand. Zero payable budget/empty purchase targets before evaluation
is not zero cash and does not prohibit a no-payment quote within the cumulative pilot allowance.
Refresh observations after an RPC error, using a bounded retry. A successful diagnostic is not itself
a repaired accounting snapshot; run the evidence reader again. Do not keep the previous error forever
or forge a new reader merely because a transient RPC request returned no result.
'''


def read(path, default=None):
    try:
        if path.stat().st_size > 128_000_000: return default   # Same bound as strategy.observations.RAW_LIMIT.
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def preserve_ledger(before, path):
    """Retain the complete accounting snapshot when a recent-page reader overwrites it."""
    after = read(path)
    try:
        if not before['reconciliation']['ledger_complete']: return
        if before['observed_at'] != after['observed_at']: return
        full, recent = before['raw']['ledger'], after['raw']['ledger']
        if not isinstance(full, list) or not isinstance(recent, list): return
        if len(full) <= len(recent): return
        by_seq = {r['seq']: r for r in full}
        if len(by_seq) != len(full): return
        for row in recent:
            if row['seq'] in by_seq and row != by_seq[row['seq']]:
                raise ValueError('recent ledger conflicts with saved accounting rows')
        # Keep the full original snapshot and a separately timestamped recent page.
        # Do not mix new accounting rows with old wallet/receipt observations.
        from copy import deepcopy
        saved = deepcopy(before)
        saved['raw']['recent_ledger'] = recent
        saved['recent_ledger_observed_at'] = after.get('ledger_observed_at')
        saved['ledger_observed_at'] = before.get('ledger_observed_at', before['observed_at'])
        save(path, saved)
    except (KeyError, TypeError):
        return  # Unknown shapes are not silently repaired or treated as empty.


# These are observation/expiry failures, not evidence that a SKU is unprofitable.
RETRYABLE_EVALUATIONS = frozenset(('stale_snapshot', 'quote_expired', 'invalid_market_clock'))
# The wholesale card: "the units drawn for you", one quote per 10 s. Each quote is a different
# lot (grade, expiry, price), so these rejections describe that lot, not the SKU.
LOT_REJECTIONS = frozenset(('over_max_total', 'nonpositive_profit', 'insufficient_profit',
                            'grade_below_minimum', 'food_shelf', 'no_same_grade_public_sale',
                            'quality_rebuy_grade', 'quality_rebuy_price'))
# Legacy modes: 3 quotes / 6 attempts per window. held-skus draws more lots inside the same
# market limits (180 s window, 10 s spacing): the 2026-11-30 ledger shows same-grade rice lots
# from 8,165 to 13,570 while this shop saw one rice quote in 30 hours.
QUOTE_TTL = 120
WINDOW_QUOTES = {'legacy': (3, 6, 1), 'held-skus': (8, 12, 3)}   # valid quotes, attempts, per SKU


def finish_observation(root, before, started, finished):
    """Called only after a provenance-checked reader completes under the tool lock.

    The whole-ledger read occurred during this call. Its conservative timestamp
    is the snapshot START, never the current clock or a recent-page timestamp.
    Preserve a still-valid quote estimate only while all pricing inputs match.
    """
    root = Path(root)
    raw_path = root/'state/shop/evidence_raw.json'
    path = root/'state/shop/evidence.json'
    try:
        # Old ledger rows leave the working file here, at the one place every reader run passes through.
        from ledger_archive import compact
        compact(root)
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        pass   # The files stay as the reader wrote them; reconciliation below decides on its own evidence.
    raw, evidence = read(raw_path), read(path)
    try:
        at = raw['observed_at']
        if (type(at) not in (int, float) or not math.isfinite(at)
                or not math.floor(started) <= at <= finished
                or evidence['observed_at'] != at
                or raw['reconciliation']['ledger_complete'] is not True
                or not isinstance(raw['raw']['ledger'], list)): return False
        if evidence.get('errors') != []:
            from strategy.reservations import RESERVATION_ERROR
            from strategy.runtime import read_evidence
            if evidence.get('errors') != [RESERVATION_ERROR]:return False
            checked=read_evidence(root,'shop',finished)
            if (not checked or checked.get('errors')!=[]
                    or checked.get('service',{}).get('unresolved')!=[]
                    or checked.get('purchase_reconciliation',{}).get('checked_at')!=at):return False
        stamp = raw.get('ledger_observed_at')
        if stamp is None:
            raw['ledger_observed_at'] = at
            raw['ledger_timestamp_basis'] = 'verified_full_reader_snapshot_start'
            save(raw_path, raw)
        # Do not overwrite an explicit timestamp with a manufactured newer one.
        if preserve_quote_estimate(root, before, evidence, raw, finished):
            save(path, evidence)
        from strategy.released_checkouts import record_completed_scan
        record_completed_scan(root, started, finished, at)
        return True
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def preserve_quote_estimate(root, before, evidence, raw, now):
    """Keep evaluation provenance across a reader refresh, not across changed terms."""
    try:
        quote = read(Path(root)/'state/shop/supply_quote.json')
        response = quote['response']; sku = quote['sku']; qid = response['quote']
        if (quote['status'] != 'quoted' or quote['http_status'] != 402
                or not 0 <= now-quote['observed_at'] < response['expires_in'] <= 120): return False
        evaluated = read(Path(root)/'.local/shop-flow.json', {}).get('evaluation', {})
        if (evaluated.get('quote') != qid or evaluated.get('result', {}).get('status') != 'evaluated'
                or not quote['observed_at'] <= evaluated['at'] <= now): return False
        item = before['catalog'][sku]; basis = item['estimate_basis']
        if basis['quote'] != qid or basis['quote_observed_at'] != quote['observed_at']: return False
        for obj, keys in [('fees', ('seller_bps','seller_fixed')),
                          ('rules', ('storage_per_day_bps',)),
                          ('money', ('gas_reserve_wei','credit_wei'))]:
            if any(before[obj][key] != evidence[obj][key] for key in keys): return False
        units = response['units']
        if len(units) != 1: return False
        unit = units[0]
        if (unit['sku'] != sku or unit['grade'] not in ('A','B','C')
                or basis['grade'] != unit['grade'] or item['kind'] != unit['kind']
                or item['unit_cost_credits'] != unit['cost']
                or basis['all_in_cost'] != response['total']): return False
        if not any(row.get('sku') == sku and row.get('kind') == unit['kind']
                   for row in raw['raw']['catalog']): return False
        normalized=None
        if basis.get('pricing_profile')=='turnover-v1':
            from strategy.runtime import read_evidence
            from strategy.buy_plan import pricing_context
            normalized=read_evidence(root,'shop',now)
            costs=pricing_context(normalized)
            if costs.get('profile')!='turnover-v1' or costs['gas_credits']!=basis['gas_reserve_credits']:return False
            if costs.get('holding_seconds',86400)!=basis.get('holding_seconds',86400):return False
        recent=None
        if basis.get('sale_reference')=='recent-v1':
            from strategy.sale_reference import recent_reference
            from strategy.buy_plan import valid_plan
            recent=recent_reference(raw,sku,unit['grade'],now)
            if recent['sale_seqs']!=basis.get('sale_seqs'):return False
            plan=valid_plan(root,now)
            if not plan or plan['id']!=basis.get('plan_id'):return False
            # The same targets the evaluator was given: lifted to the owner's shelf price, and by the lot's grade.
            from strategy.buy_plan import quote_targets
            planned=next((t for t in quote_targets(root,plan,normalized,quote,now) if t['sku']==sku),None)
            if not planned:return False
            if basis.get('source')=='recent_public_sales':
                if recent['sale_seq']!=basis['sale_seq'] or recent['actual_sale_price']!=basis['actual_sale_price']:return False
                listing=next(r['list_price'] for r in raw['raw']['catalog'] if r.get('sku')==sku)
                if basis['reference_price']!=min(recent['actual_sale_price'],planned['pricing']['expected_sale_price'],listing):return False
        if basis.get('source')=='repeated_direct_demand':
            from strategy.buy_plan import valid_plan,quote_targets
            plan=valid_plan(root,now)
            if not plan or plan['id']!=basis.get('plan_id'):return False
            target=next((t for t in quote_targets(root,plan,normalized,quote,now) if t['sku']==sku),None)
            if not target or target.get('pricing',{}).get('expected_sale_price')!=basis['reference_price']:return False
            from strategy.buy_plan import demand_count
            if demand_count(plan,target,now)<2 or response['total']>target['max_total_credits']:return False
            if recent is not None:
                if recent['sale_seqs']:return False
            elif any(r.get('kind')=='settle' and r.get('data',{}).get('sku')==sku
                     and r['data'].get('grade')==unit['grade'] for r in raw['raw']['ledger']):return False
        else:
            sale = next((r for r in raw['raw']['ledger'] if r.get('seq') == basis['sale_seq']), None)
            data = (sale or {}).get('data', {})
            if (not sale or sale['kind'] != 'settle' or data.get('sku',data.get('item')) != sku
                    or data.get('grade') != unit['grade'] or data.get('amount') != basis.get('actual_sale_price',basis['reference_price'])): return False
        # Copy only the evaluator's fields. Never copy old financial/stock timestamps.
        target = evidence.setdefault('catalog', {}).setdefault(sku, {})
        for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','estimate_basis'):
            target[key] = deepcopy(item[key])
        return True
    except (KeyError, TypeError, ValueError, AttributeError, StopIteration):
        return False


class ShopFlow:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / '.local/shop-flow.json'

    def state(self, now):
        state = read(self.path, None) if self.path.exists() else {}
        try:
            calls = state.get('calls', [])
            if not isinstance(calls, list): raise ValueError('calls')
            state['calls'] = [c for c in calls if now - 300 < c['at'] <= now]
            state['quotes'] = [q for q in state.get('quotes', []) if now - 3600 < q['at'] <= now]
            return state
        except (TypeError, KeyError, ValueError, AttributeError):
            return None

    def quote_wait(self, now):
        state=self.state(now)
        if state is None:return 60
        until=state.get('quote_not_before',0)
        if type(until) not in (int,float) or not math.isfinite(until):return 60
        return max(0,math.ceil(until-now))

    def quote_started(self, now):
        """Called under execution_lock immediately before the actual quote request."""
        state=self.state(now)
        if state is None:raise ValueError('Quote pacing state unreadable')
        state['quote_not_before']=now+11  # Market requires 10s; leave 1s margin.
        save(self.path,state)

    @staticmethod
    def revised_plan(row, analyst):
        return (row.get('reason',row.get('result',{}).get('reason')) in
                ('no_same_grade_public_sale','over_max_total','invalid_plan_price','nonpositive_profit','insufficient_profit')
                and isinstance(analyst,dict) and bool(analyst.get('targets'))
                and analyst.get('at',0)>row.get('at',float('inf'))
                and analyst.get('id')!=row.get('plan_id'))

    def feedback(self, name, result):
        if name not in ('shop_evidence', 'shop_supply_quote', 'shop_recent_ledger', 'shop_quote_evaluate', 'shop_purchase'):
            return
        state = self.state(time.time())
        if state is None: return
        # Tool observations can be double-wrapped by the official runner.
        data = result
        if isinstance(data, str):
            try: data = json.loads(data)
            except ValueError: data = {'error': 'unreadable tool response'}
        if isinstance(data, dict) and isinstance(data.get('result'), dict): data = data['result']
        if not isinstance(data, dict): data = {'error': 'non-object tool response'}
        fields = ('status', 'reason', 'error', 'errors', 'quote', 'sku', 'estimated_net_profit_credits')
        state['last'] = {'tool': name, 'at': time.time(), 'result': {k: data[k] for k in fields if k in data}}
        if name=='shop_supply_quote':
            status=data.get('status')
            if status=='rate_limited':
                response=data.get('response')
                wait=response.get('wait') if isinstance(response,dict) else None
                delay=math.ceil(wait)+1 if type(wait) in (int,float) and math.isfinite(wait) and 0<=wait<=3600 else 11
                state['quote_not_before']=max(state.get('quote_not_before',0),time.time()+delay)
            attempt=next((q for q in reversed(state.get('quotes',[]))
                          if q['sku']==data.get('sku') and 0<=time.time()-q['at']<=180),None)
            if attempt is not None:attempt['status']=status
        if name == 'shop_purchase':
            try:
                from quote_compare import purchase_result
                purchase_result(self.root, data)
            except (OSError, ValueError, TypeError, KeyError, AttributeError): pass
        if name == 'shop_quote_evaluate':
            from strategy.buy_plan import valid_plan
            current=valid_plan(self.root,time.time())
            state['last']['plan_id']=current.get('id') if current else None
            quote = read(self.root/'state/shop/supply_quote.json', {})
            state['evaluation'] = dict(state['last'], quote=(quote.get('response') or {}).get('quote'))
        if name == 'shop_quote_evaluate' and data.get('status') == 'rejected' and data.get('reason') in RETRYABLE_EVALUATIONS:
            qid = (quote.get('response') or {}).get('quote')
            retry = state.get('observation_retry', {})
            state['observation_retry'] = {'quote':qid, 'attempts':
                retry.get('attempts',0)+1 if retry.get('quote')==qid else 1}
        if (name == 'shop_quote_evaluate' and data.get('status') == 'rejected'
                and data.get('reason') not in RETRYABLE_EVALUATIONS):
            sku = quote.get('sku')
            if sku:
                attempt=next((q for q in reversed(state.get('quotes',[])) if q['sku']==sku),{})
                state.setdefault('rejections',{})[sku] = {'at':time.time(),'reason':data.get('reason','rejected'),
                    'plan_id':state['last'].get('plan_id'),'window':attempt.get('window')}
        save(self.path, state)

    def plan(self, context, preparation, state, now):
        batch=context.get('validation_batch',{})
        if batch.get('enabled') and batch.get('status')!='acquiring':
            return {'wait':60,'reason':batch.get('reason','Validation batch paused')}
        stage = preparation['stage']
        issues = preparation.get('evidence_issues', [])
        # Actual tool/source defects still go through the existing repair workflow.
        if preparation.get('tool_repairs') or preparation.get('missing'): return None
        if stage in ('refresh_evidence', 'repair_evidence'):
            if any(i.startswith(('size:', 'shape:', 'parse:', 'round:', 'source:')) for i in issues): return None
            failures = [c for c in state['calls'] if c['step'] == 'recover_observation']
            if any(i.startswith('fields:') for i in issues) and len(failures) >= 3:
                return None  # Bounded retry exhausted: normal diagnosis, not an endless read loop.
            step = 'recover_observation' if any(i.startswith('fields:') for i in issues) else 'refresh_observation'
            return {'step': step, 'action': 'shop_evidence', 'args': {},
                    'reason': 'Refresh the actual financial/inventory snapshot; keep unknown fields until successful.'}
        if stage != 'ready': return None
        analyst = context.get('analyst_plan')
        if analyst is not None and not analyst.get('targets'):
            return {'wait':60,'reason':'Await a current nonempty validated Opus purchase plan'}
        analysis = context.get('inventory_analysis', {})
        quote = context.get('purchase_handoff', {}).get('quote')
        if quote and quote.get('sku') in self.just_bought():
            # 2026-12-03 16:15: forty seconds after paying, the paid quote was still read as a waiting one
            # ("too close to expiry") and the rest of the supply window was spent waiting for it to lapse.
            # A confirmed purchase ends its quote: go on to the next lot.
            quote = None
            context = dict(context, purchase_handoff=dict(context.get('purchase_handoff') or {}, quote=None))
        try:
            from quote_compare import review
            compared = review(self.root, context, now)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            compared = None                         # Unreadable comparison state never blocks ordinary buying.
        if compared: return compared
        if quote:
            qid = quote['response']['quote']
            if analyst is not None and quote['sku'] not in {t['sku'] for t in analyst['targets']}:
                return {'wait':max(1,quote.get('remaining_seconds',0)+1),'reason':'Old quote outside current analyst plan; never pay'}
            if quote.get('remaining_seconds', 0) < 10:
                return {'wait': 10, 'reason': 'Quote too close to expiry; never extend it.'}
            from strategy.purchase_quality import check
            quality = check(context['purchase_handoff'], now)
            if quality['status'] == 'rejected':
                from quote_rotation import replaceable
                if replaceable(self.root,context,now):
                    next_step=self.next_quote(context,state,now,exclude={quote['sku']})
                    if next_step:return dict(next_step,reason=quality['reason']+'; skip unpaid lot and try next eligible SKU')
                return {'wait':quote['remaining_seconds']+1,'reason':quality['reason']+'; never pay this lot'}
            if quality['status'] == 'blocked':
                return {'step':'recover_quote_observation','action':'shop_evidence','args':{},
                        'reason':quality['reason']+'; refresh before any payment'}
            profit=context.get('purchase_profit_check',{})
            if profit.get('quote')==qid and profit.get('status')=='rejected':
                from quote_rotation import replaceable
                if replaceable(self.root,context,now):
                    next_step=self.next_quote(context,state,now,exclude={quote['sku']})
                    if next_step:return dict(next_step,reason=profit['reason']+'; try next eligible SKU')
                return {'wait':quote['remaining_seconds']+1,'reason':profit['reason']+'; never pay this lot'}
            evaluated = state.get('evaluation', {})
            if evaluated.get('quote') == qid and evaluated.get('result', {}).get('status') == 'rejected':
                if self.revised_plan(evaluated,analyst):
                    return {'step':'evaluate','action':'shop_quote_evaluate','args':{},
                            'reason':'New validated pricing plan: re-evaluate the same unexpired quote; never bypass evaluation.'}
                if evaluated['result'].get('reason') == 'stale_snapshot':
                    retry = state.get('observation_retry', {})
                    if retry.get('quote') != qid or retry.get('attempts',0) < 2:
                        raw = read(self.root/'state/shop/evidence_raw.json', {})
                        if raw.get('observed_at',0) <= evaluated['at'] or not raw.get('ledger_observed_at'):
                            return {'step':'recover_quote_observation','action':'shop_evidence','args':{},
                                    'reason':'Observation failure is not SKU rejection; refresh before re-evaluating the same unexpired quote.'}
                        return {'step':'evaluate','action':'shop_quote_evaluate','args':{},
                                'reason':'Re-evaluate the SAME quote after fresh observations; price and payment limits remain.'}
                from quote_rotation import replaceable
                if replaceable(self.root,context,now):
                    next_step=self.next_quote(context,state,now,exclude={quote['sku']})
                    if next_step:return next_step
                return {'wait': quote['remaining_seconds'] + 1, 'reason': 'Actual quote rejected; preserve it until safe replacement or expiry.'}
            if quote.get('evaluation_quote') != qid:
                raw = read(self.root/'state/shop/evidence_raw.json', {})
                at = raw.get('ledger_observed_at', 0)
                if not isinstance(at, (int, float)) or not 0 <= now - at <= 120:
                    return {'step': 'recent_sales', 'action': 'shop_recent_ledger', 'args': {},
                            'reason': 'Read recent actual settlements before evaluating the saved quote.'}
                return {'step': 'evaluate', 'action': 'shop_quote_evaluate', 'args': {},
                        'reason': 'Evaluate the SAME quote using actual costs, grade, expiry, fees and sale evidence.'}
            targets = analysis.get('targets', [])
            if (analysis.get('max_supply_total_credits', 0) > 0
                    and quote['response'].get('total',0)<=analysis['max_supply_total_credits']
                    and any(t.get('sku') == quote['sku'] and t.get('needed', 0) > 0 for t in targets)):
                second = self.second_lot(context, state, quote, now)
                if second: return second
                return {'step': 'purchase', 'action': 'shop_purchase',
                        'args': {'sku': quote['sku'], 'qty': quote['qty'], 'request_id': 'flow-' + qid},
                        'reason': 'Model may complete this evaluated quote through unchanged policy/wallet gates, or hold for a concrete current risk.'}
            return {'wait': quote['remaining_seconds'] + 1, 'reason': 'Evaluated quote has no authorized target/budget; do not pay.'}
        saved_path = self.root/'state/shop/supply_quote.json'
        saved = read(saved_path, None) if saved_path.exists() else {}
        if not isinstance(saved, dict): return None
        if saved.get('status') in ('requesting', 'uncertain'):
            return None  # Preserve and reconcile the existing intent, never replace it.
        return self.next_quote(context,state,now)

    def second_lot(self, context, state, quote, now):
        """Before paying an evaluated lot, draw one more lot of the same SKU to compare."""
        try:
            batch=context.get('validation_batch',{});timing=context.get('supply_timing',{})
            if batch.get('mode')!='held-skus' or timing.get('status')!='estimated':return None
            until=state.get('quote_not_before',0)
            if type(until) not in (int,float) or not math.isfinite(until):return None
            pacing=max(0,math.ceil(until-now))
            window=str(round(timing['opens_at_local']-timing['local_minus_market_seconds']))
            attempts=[q for q in state['quotes'] if q['window']==window]
            valid_cap,attempt_cap,sku_cap=WINDOW_QUOTES['held-skus']
            used=[q['sku'] for q in attempts if q.get('status')!='rate_limited']
            if len(attempts)>=attempt_cap or len(used)>=valid_cap or used.count(quote['sku'])>=sku_cap:return None
            from quote_compare import want_second
            if not want_second(self.root,quote,timing,pacing,now):return None
            if pacing:return {'wait':pacing,'reason':'Comparison: wait for the quote interval before drawing a second lot'}
            return {'step':'quote','action':'shop_supply_quote','args':{'sku':quote['sku']},'window':window,
                    'deadline':timing.get('closes_at_local',now+timing.get('seconds_until_close',180)),
                    'reason':'Comparison: hold this evaluated lot and draw one more lot of the same SKU; the better one is paid.'}
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            return None

    def next_quote(self,context,state,now,exclude=()):
        analysis=context.get('inventory_analysis',{})
        analyst=context.get('analyst_plan')
        batch=context.get('validation_batch',{})
        pilot = analysis.get('sales_first') or {}
        initial = analysis.get('initial_stock') or {}
        if (pilot.get('name') != 'pilot' or pilot.get('remaining_spend_credits', 0) <= 0
                or initial.get('remaining_units', 0) <= 0): return None
        timing = context.get('supply_timing', {})
        if timing.get('status') != 'estimated':
            return {'step': 'refresh_observation', 'action': 'shop_evidence', 'args': {}, 'reason': 'Refresh market-clock window.'}
        if not timing.get('open'):
            return {'wait': min(60, max(1, timing.get('seconds_until_open', 30))), 'reason': 'Wait near the market-clock supply window.'}
        until=state.get('quote_not_before',0)
        if type(until) not in (int,float) or not math.isfinite(until):return {'wait':60,'reason':'Inspect quote pacing state'}
        if now<until:return {'wait':math.ceil(until-now),'reason':'Respect quote request interval and server retry wait'}
        # Window identity is in market time, so small clock-offset refreshes cannot reset the cap.
        window = str(round(timing['opens_at_local'] - timing['local_minus_market_seconds']))
        attempts=[q for q in state['quotes'] if q['window']==window]
        held=batch.get('mode')=='held-skus'
        valid_cap,attempt_cap,sku_cap=WINDOW_QUOTES['held-skus' if held else 'legacy']
        if len(attempts)>=attempt_cap:
            return {'wait':60,'reason':('Six' if attempt_cap==6 else str(attempt_cap))+' total attempts in this window including rate limits'}
        used = [q['sku'] for q in attempts if q.get('status')!='rate_limited']
        if len(used) >= valid_cap:
            return {'wait': 60, 'reason': ('Three' if valid_cap==3 else str(valid_cap))+' quote attempts in this window; no uncontrolled polling.'}
        rejected={sku for sku,row in state.get('rejections',{}).items() if 0<=now-row['at']<3600
                  and row.get('reason') not in RETRYABLE_EVALUATIONS
                  and not self.revised_plan(row,analyst)
                  and not (batch.get('enabled') and row.get('window')!=window)
                  # Another lot of the same SKU may still qualify within this window.
                  and not (held and row.get('reason') in LOT_REJECTIONS)}
        # Observed 2026-11-30 19:37: asking again for a SKU whose quote is still waiting returns
        # the SAME quote id and lot. A different lot can only be drawn after that quote's 120 s.
        last_quote={}
        for q in attempts:
            if q.get('status')!='rate_limited':last_quote[q['sku']]=max(q['at'],last_quote.get(q['sku'],0))
        # A lot we paid for is gone from the market's waiting quotes (market/server.py supply_paid pops it), so the
        # same SKU can be drawn again at once. The plan still decides whether a second unit of it may be held.
        bought=self.just_bought()
        for sku in bought:last_quote.pop(sku,None)
        candidates = [c for c in context.get('quote_candidates', [])
                      if used.count(c['sku'])<sku_cap and now-last_quote.get(c['sku'],-1e9)>=QUOTE_TTL+5
                      and c['sku'] not in rejected and c['sku'] not in exclude]
        if not candidates: return {'wait':60,'reason':'No untried eligible plan target; respect rejected-SKU cooldown'}
        if batch.get('mode')=='held-skus':
            # A window allows three quotes. Give unexamined plan SKUs their turn
            # before repeating the previous window's lots, keeping plan order on ties.
            latest_attempt={}
            for attempt in state['quotes']:
                if attempt['window']!=window and attempt.get('status')!='rate_limited':
                    sku=attempt['sku']
                    latest_attempt[sku]=max(attempt['at'],latest_attempt.get(sku,0))
            # Within the window, SKUs drawn less often go first; a SKU is never re-quoted
            # back to back because the caller excludes the lot it has just rejected.
            candidates.sort(key=lambda item: (used.count(item['sku']),latest_attempt.get(item['sku'],0)))
            # Owner, 2026-12-03: a product that sold within thirty minutes (its price level is above the base) and
            # was just bought gets its second unit before other products take the rest of the window.
            hot=self.hot(bought)
            candidates.sort(key=lambda item: item['sku'] not in hot)
        return {'step': 'quote', 'action': 'shop_supply_quote', 'args': {'sku': candidates[0]['sku']},
                'window': window, 'deadline':timing.get('closes_at_local', now+timing.get('seconds_until_close',180)), 'reason': 'Unpriced verified demand: get one no-payment quote despite zero pre-evaluation payable budget.'}

    def just_bought(self):
        """The SKU of the saved quote when that very quote was paid and confirmed, else nothing."""
        try:
            saved=read(self.root/'state/shop/supply_quote.json',{});paid=read(self.root/'state/shop/purchases.json',{})
            row=paid.get('flow-'+saved['response']['quote'])
            if isinstance(row,dict) and row.get('status')=='confirmed' and row.get('sku')==saved['sku']:return {saved['sku']}
        except (KeyError,TypeError,AttributeError,ValueError,OSError):pass
        return set()

    def hot(self, skus):
        try:
            from strategy.price_ladder import levels,rule
            from strategy.runtime import policy
            row=rule(policy()['shop'])
            if row is None:return set()
            book=levels(self.root)
            return {sku for sku in skus if type((book.get(sku+':B') or {}).get('percent')) is int
                    and book[sku+':B']['percent']>row['base_percent']}
        except (KeyError,TypeError,AttributeError,ValueError,OSError):return set()

    def complete(self, model, messages, toolbox, context, preparation, **kwargs):
        now = time.time(); state = self.state(now)
        if state is None: return PurchaseRepair.sleep(60, 'Unreadable flow state; preserve and inspect it')
        # 2026-12-11 10:20: a paid purchase stayed 'paid_unconfirmed' and this role slept on it for good.
        # Ask the market again for that confirmation (no transfer) before any other inventory step.
        try:
            shared = getattr(toolbox, 'shared', None)
            if shared is not None:
                from purchase_confirm import retry
                with shared.execution_lock:
                    again = retry(self.root, shared.ctx['market'], shared.ctx['tokens']['shop'], now)
                if again: return PurchaseRepair.sleep(again['wait'], again['reason'])
        except (KeyError, TypeError, AttributeError, OSError, ValueError): pass
        plan = self.plan(context, preparation, state, now)
        if plan is None: return None
        if 'wait' in plan: return PurchaseRepair.sleep(plan['wait'], plan['reason'])
        tool = toolbox.tools.get(plan['action'])
        if not tool or (plan['action'] != 'shop_purchase' and tool['perm'].get('wallet')): return None
        if len(state['calls']) >= 24:
            return PurchaseRepair.sleep(60, 'Flow model budget: at most twenty-four turns per five minutes')
        health = getattr(model, 'health', {})
        if health.get('retry_after', 0) > now:
            return PurchaseRepair.sleep(health['retry_after'] - now + 1, 'Model cooldown; flow call not consumed')
        if state['calls'] and now - state['calls'][-1]['at'] < 5:
            return PurchaseRepair.sleep(5, 'Bounded flow pacing')
        body = (GUIDE + '\nOne focused shop step. Original notes stay on disk. Do not reinterpret an old '
                'refusal as a new incident. Current unresolved financial evidence remains binding. '
                'Choose the supplied action with exact args, or sleep with a concrete current risk. '
                'No forge, invented fields, payments outside the supplied step, or self-certified success. '
                'The harness does not execute your response here; ordinary execution gates apply.\n'
                + json.dumps({'next_step': plan, 'current_context': context, 'preparation': preparation,
                              'actual_last_result': state.get('last'), 'tool_description': tool.get('description')}, ensure_ascii=False))
        state['calls'].append({'at': now, 'step': plan['step']})
        save(self.path, state)
        try:
            options=dict(kwargs)
            options['max_tokens']=min(options.get('max_tokens',1200),1200)
            remaining=(plan['deadline']-time.time() if plan['step']=='quote'
                       else (context.get('purchase_handoff',{}).get('quote') or {}).get('remaining_seconds',60))
            options['timeout']=max(5,min(options.get('timeout',45),45,remaining-8))
            raw = model.complete([messages[0], {'role': 'user', 'content': body}], **options)
            move = json.loads(raw)
            if move.get('action') == 'sleep':
                return PurchaseRepair.sleep(30, str(move.get('args', {}).get('why', move.get('thought', 'Model holds this step')))[:500])
            if move.get('action') != plan['action'] or move.get('args') != plan['args']:
                raise ValueError('Expected the supplied step and exact args, or a justified hold')
            if plan['step'] == 'quote' and time.time() >= plan['deadline']-5:
                return PurchaseRepair.sleep(5,'Quote window ended during model decision; refresh schedule before request')
            if plan['step'] == 'quote':
                state['quotes'].append({'at': now, 'window': plan['window'], 'sku': plan['args']['sku']})
            save(self.path, state)
            return raw
        except Exception as error:
            state['last'] = {'tool': 'flow_model', 'at': now, 'result': {'error': type(error).__name__}}
            save(self.path, state)
            return PurchaseRepair.sleep(15, 'Flow response invalid or unavailable; no tool action executed')
