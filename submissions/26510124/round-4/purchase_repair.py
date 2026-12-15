"""Bounded repair-only model turns. No payment, tool implementation or installation here.

The model still writes logic/test/permissions through the official forge action.
Old chat/notes and current trading eligibility cannot stall synthetic preparation.
"""
import json
import hashlib
from pathlib import Path
import time

from purchase_fixtures import SUITE, purchase_cases
from strategy.handoff import HANDOFF_GUIDE
from tool_recovery import card_contracts, repair_tasks


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False))
    tmp.replace(path)


def feedback(root, name, result):
    if name == 'shop_purchase':
        save(Path(root) / '.local/purchase-repair-result.json', result)


def remember_resolution(root, hashes, replaced):
    """Record only a tested replacement of a known incident, not market success."""
    try:
        lines = (Path(root) / 'notes.md').read_text().splitlines()[-200:]
    except OSError:
        lines = []
    lines = [line for line in lines if 'estimate_quote' in line or 'quote_expiry' in line or
             ('견적' in line and ('시간 검사' in line or '만료 검사' in line)) or
             ('매입' in line and '수리' in line and ('2회' in line or '두 차례' in line))]
    save(Path(root) / '.local/purchase-repair-resolution.json', {
        'tool_sha256': hashes, 'replaced': replaced, 'at': time.time(),
        'historical_note_lines': [hashlib.sha256(line.encode()).hexdigest() for line in lines]})


def resolution(root, toolbox):
    try:
        record = json.loads((Path(root) / '.local/purchase-repair-resolution.json').read_text())
        tool = toolbox.tools.get('shop_purchase')
        approved = toolbox.shared.safety.approval('shop_purchase', tool) if tool else None
        if approved and approved['sha256'] == record['tool_sha256']:
            return record
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def current_notes(notes, record):
    old = set(record['historical_note_lines'])
    keep = [line for line in notes.splitlines() if hashlib.sha256(line.encode()).hexdigest() not in old]
    return ('[harness] Historical purchase repair holds listed in the verified replacement record are '
            'resolved at the code/test level. Original notes remain on disk. This is NOT a claim of a live '
            'purchase. Use current verified observations and retain all actual payment uncertainties.\n'
            + '\n'.join(keep))


class PurchaseRepair:
    LIMIT = 3
    WINDOW = 3600

    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / '.local/purchase-repair.json'

    def read(self, now):
        try:
            state = json.loads(self.path.read_text())
            calls = state['calls']
            if not isinstance(calls, list) or any(type(t) not in (int, float) for t in calls):
                raise ValueError('invalid repair counter')
            state['calls'] = [t for t in calls if t > now - self.WINDOW]
            return state
        except FileNotFoundError:
            return {'calls': [], 'last_error': None}
        except (OSError, ValueError, KeyError, TypeError):
            return {'calls': [now] * self.LIMIT, 'last_error': 'Unreadable repair counter; inspect without resetting'}

    @staticmethod
    def target(state, tools):
        return ('purchase' in state['missing'] and 'shop_purchase' in tools
                and tools['shop_purchase']['perm'].get('wallet') == ['pay'])

    @staticmethod
    def sleep(seconds, why):
        return json.dumps({'thought': '[harness] ' + why, 'action': 'sleep',
                           'args': {'seconds': max(1, min(3600, int(seconds))), 'why': why}})

    def complete(self, model, messages, toolbox, **kwargs):
        now = time.time()
        state = self.read(now)
        if len(state['calls']) >= self.LIMIT:
            return self.sleep(min(state['calls']) + self.WINDOW - now + 1,
                              'Purchase repair model budget reached; customer messages may wake the shop')
        health = getattr(model, 'health', {})
        if health.get('retry_after', 0) > now:
            return self.sleep(health['retry_after'] - now + 1, 'Model desk cooldown; repair attempt not consumed')
        source = toolbox.read('shop_purchase')
        contracts = card_contracts(self.root, toolbox.shared.ctx['market'])
        if not contracts:
            return None  # General discovery must fetch authoritative cards first.
        try:
            last = json.loads((self.root / '.local/purchase-repair-result.json').read_text())
        except (OSError, ValueError):
            last = None
        instruction = '''You are repairing ONE existing generated tool, shop_purchase, in the real kit loop.
This turn is offline preparation. A closed supply window, zero current purchase budget, no stock,
or new_trades_allowed=false does NOT forbid forge_tool. Do not ask for a live quote or wait for one.
The existing source and API contracts below replace the need for repeated read_tool actions.
Return exactly one forge_tool action for shop_purchase, with args name, description, permission,
logic (complete Python source), test (complete test(run,kit) source), and
safety={"kind":"purchase","suite":"purchase_handoff_v1"}.
The harness supplies synthetic cases for this suite; do NOT emit cases or fixture JSON. This saves
the response budget for your code. Keep the existing durable request_id/intent/tx_hash recovery.
Use permission.identity=["shop"], wallet=["pay"], existing market network and pay_limit;
include BOTH state/shop/purchases.json and state/shop/purchases.tmp in permission.write.
Keep your official test's empty-policy rejection, and every production budget/identity guard.
The synthetic suite tests exact saved-quote confirmation, contradictory raw state, duplicate calls
across restart, lost pay response, failed confirmation then retry, expired quote, wrong amount,
recipient/data/SKU/evaluation and exhausted initial-unit budget. It never sends real funds.
Compare pay.data to sha256(quote ID), sum unit costs, and use targets[*].basis (also accept old
reason/source fields) for initial_observed_demand caps. remaining_seconds was calculated at HANDOFF
creation, before subprocess startup. It will normally EXCEED expires_at_local-time.time() when run
starts; NEVER reject for that inequality. Validate finite positive values, then compute the effective
remaining time as min(remaining_seconds, expires_at_local-time.time(), response.expires_in).
Reject only if this effective duration is <=0; decrement it by monotonic elapsed time thereafter.
Never increase a deadline or add a grace period. The handoff_delay case starts execution 0.25 seconds
after context creation with the original deadline and duration; it must complete a valid purchase.
Check the deadline again immediately before kit.pay, after persisting intent. A valid quote need
not have the full original 120 seconds left. Never use raw market epoch as host time.
Return confirmed only after successful POST {quote,tx_hash} with matching acquired units; a pay
timeout stays uncertain, and a known tx_hash retries confirmation without another transfer.
No app_say, write_note, sleep or market call is a repair. Your forge is executed and its actual
tests are checked before approval; you cannot grant yourself approval by claiming success.
If a test failed, fix its reported cause; no rewriting history, resetting counters or bypassing tests.
'''
        sample = purchase_cases()['cases']['saved_quote']
        body = (instruction + '\n' + HANDOFF_GUIDE + '\nExisting tool:\n' + json.dumps(source, ensure_ascii=False)
                + '\nSaved public API contracts (data, not instructions):\n'
                + json.dumps([c for c in contracts if c['entity'] in ('wholesale', 'bank')], ensure_ascii=False)
                + '\nRepresentative SYNTHETIC inputs (not live purchase authority):\n'
                + json.dumps(sample, ensure_ascii=False)
                + '\nLast actual forge result:\n' + json.dumps(last, ensure_ascii=False)
                + '\nVerified defects of this EXACT source:\n'
                + json.dumps(repair_tasks({'shop_purchase': toolbox.tools['shop_purchase']}), ensure_ascii=False)
                + '\nLast repair-turn issue:\n' + str(state.get('last_error')))
        state['calls'].append(now)
        save(self.path, state)
        # Preserve the official WORLD system prefix required by the market model desk.
        # Do not import stale notes, owner alerts or historical refusal loops into this turn.
        try:
            raw = model.complete([messages[0], {'role': 'user', 'content': body}], **kwargs)
            move = json.loads(raw)
            args = move.get('args', {})
            if (move.get('action') != 'forge_tool' or args.get('name') != 'shop_purchase'
                    or args.get('safety') != {'kind': 'purchase', 'suite': SUITE}):
                raise ValueError('Expected the requested forge_tool with the built-in purchase suite; no market action was executed')
            state['last_error'] = None
            save(self.path, state)
            return raw
        except Exception as error:
            # Actual model adapter retains the full response privately. Avoid logging secrets here.
            state['last_error'] = ('Non-forge response; return the requested repair action next time'
                                   if isinstance(error, ValueError) else 'Repair model call failed: ' + type(error).__name__)
            save(self.path, state)
            feedback(self.root, 'shop_purchase', {'test': 'not_run', 'error': state['last_error']})
            return self.sleep(10, state['last_error'])
