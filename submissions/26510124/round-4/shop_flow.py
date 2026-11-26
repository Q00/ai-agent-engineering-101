"""Bounded next-step coordination. Market tools and decisions remain model-authored.

No network, signer, payment implementation or generated tool installation here.
The ordinary role-toolbox gates revalidate every returned action at execution time.
"""
import json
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
        if path.stat().st_size > 32_000_000: return default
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
        if name == 'shop_quote_evaluate':
            quote = read(self.root/'state/shop/supply_quote.json', {})
            state['evaluation'] = dict(state['last'], quote=(quote.get('response') or {}).get('quote'))
        if name == 'shop_quote_evaluate' and data.get('status') == 'rejected':
            sku = quote.get('sku')
            if sku:
                state.setdefault('rejections',{})[sku] = {'at':time.time(),'reason':data.get('reason','rejected')}
        save(self.path, state)

    def plan(self, context, preparation, state, now):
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
        if quote:
            qid = quote['response']['quote']
            if analyst is not None and quote['sku'] not in {t['sku'] for t in analyst['targets']}:
                return {'wait':max(1,quote.get('remaining_seconds',0)+1),'reason':'Old quote outside current analyst plan; never pay'}
            if quote.get('remaining_seconds', 0) < 10:
                return {'wait': 10, 'reason': 'Quote too close to expiry; never extend it.'}
            evaluated = state.get('evaluation', {})
            if evaluated.get('quote') == qid and evaluated.get('result', {}).get('status') == 'rejected':
                return {'wait': quote['remaining_seconds'] + 1, 'reason': 'Actual quote rejected; wait for expiry before another lot.'}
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
                    and any(t.get('sku') == quote['sku'] and t.get('needed', 0) > 0 for t in targets)):
                return {'step': 'purchase', 'action': 'shop_purchase',
                        'args': {'sku': quote['sku'], 'qty': quote['qty'], 'request_id': 'flow-' + qid},
                        'reason': 'Model may complete this evaluated quote through unchanged policy/wallet gates, or hold for a concrete current risk.'}
            return {'wait': quote['remaining_seconds'] + 1, 'reason': 'Evaluated quote has no authorized target/budget; do not pay.'}
        saved_path = self.root/'state/shop/supply_quote.json'
        saved = read(saved_path, None) if saved_path.exists() else {}
        if not isinstance(saved, dict): return None
        if saved.get('status') in ('requesting', 'uncertain'):
            return None  # Preserve and reconcile the existing intent, never replace it.
        pilot = analysis.get('sales_first') or {}
        initial = analysis.get('initial_stock') or {}
        if (pilot.get('name') != 'pilot' or pilot.get('remaining_spend_credits', 0) <= 0
                or initial.get('remaining_units', 0) <= 0): return None
        timing = context.get('supply_timing', {})
        if timing.get('status') != 'estimated':
            return {'step': 'refresh_observation', 'action': 'shop_evidence', 'args': {}, 'reason': 'Refresh market-clock window.'}
        if not timing.get('open'):
            return {'wait': min(60, max(1, timing.get('seconds_until_open', 30))), 'reason': 'Wait near the market-clock supply window.'}
        # Window identity is in market time, so small clock-offset refreshes cannot reset the cap.
        window = str(round(timing['opens_at_local'] - timing['local_minus_market_seconds']))
        used = [q['sku'] for q in state['quotes'] if q['window'] == window]
        if len(used) >= 3: return {'wait': 60, 'reason': 'Three quote attempts in this window; no uncontrolled polling.'}
        rejected={sku for sku,row in state.get('rejections',{}).items() if 0<=now-row['at']<3600}
        candidates = [c for c in context.get('quote_candidates', []) if c['sku'] not in used and c['sku'] not in rejected]
        if not candidates: return {'wait':60,'reason':'No untried eligible plan target; respect rejected-SKU cooldown'}
        return {'step': 'quote', 'action': 'shop_supply_quote', 'args': {'sku': candidates[0]['sku']},
                'window': window, 'reason': 'Unpriced verified demand: get one no-payment quote despite zero pre-evaluation payable budget.'}

    def complete(self, model, messages, toolbox, context, preparation, **kwargs):
        now = time.time(); state = self.state(now)
        if state is None: return PurchaseRepair.sleep(60, 'Unreadable flow state; preserve and inspect it')
        plan = self.plan(context, preparation, state, now)
        if plan is None: return None
        if 'wait' in plan: return PurchaseRepair.sleep(plan['wait'], plan['reason'])
        tool = toolbox.tools.get(plan['action'])
        if not tool or (plan['action'] != 'shop_purchase' and tool['perm'].get('wallet')): return None
        if len(state['calls']) >= 12:
            return PurchaseRepair.sleep(60, 'Flow model budget: at most twelve turns per five minutes')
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
            raw = model.complete([messages[0], {'role': 'user', 'content': body}], **kwargs)
            move = json.loads(raw)
            if move.get('action') == 'sleep':
                return PurchaseRepair.sleep(30, str(move.get('args', {}).get('why', move.get('thought', 'Model holds this step')))[:500])
            if move.get('action') != plan['action'] or move.get('args') != plan['args']:
                raise ValueError('Expected the supplied step and exact args, or a justified hold')
            if plan['step'] == 'quote':
                state['quotes'].append({'at': now, 'window': plan['window'], 'sku': plan['args']['sku']})
            save(self.path, state)
            return raw
        except Exception as error:
            state['last'] = {'tool': 'flow_model', 'at': now, 'result': {'error': type(error).__name__}}
            save(self.path, state)
            return PurchaseRepair.sleep(15, 'Flow response invalid or unavailable; no tool action executed')
