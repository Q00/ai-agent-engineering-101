"""Bounded model-authored checkout repair through the ordinary forge admission path."""
import json
from pathlib import Path
import time

from checkout_fixtures import SUITE, checkout_cases
from purchase_repair import PurchaseRepair, save
from tool_recovery import card_contracts, repair_tasks


def feedback(root, name, result):
    if name == 'shop_checkout':
        save(Path(root) / '.local/checkout-repair-result.json', result)


class CheckoutRepair(PurchaseRepair):
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / '.local/checkout-repair.json'

    @staticmethod
    def target(state, tools):
        return 'checkout' in state['missing'] and 'shop_checkout' in tools

    def complete(self, model, messages, toolbox, **kwargs):
        now = time.time()
        budget = toolbox.shared.repair_budget
        if not budget.available('shop_checkout', now):
            # No model expense when the real forge budget cannot admit its output.
            return self.sleep(60, 'Checkout forge budget unavailable; waiting customers can wake the shop')
        state = self.read(now)
        if len(state['calls']) >= self.LIMIT:
            return self.sleep(min(state['calls']) + self.WINDOW - now + 1,
                              'Checkout repair model budget reached; waiting customers can wake the shop')
        health = getattr(model, 'health', {})
        if health.get('retry_after', 0) > now:
            return self.sleep(health['retry_after'] - now + 1, 'Model desk cooldown; repair attempt not consumed')
        contracts = card_contracts(self.root, toolbox.shared.ctx['market'])
        if not contracts:
            return None
        try:
            last = json.loads((self.root / '.local/checkout-repair-result.json').read_text())
        except (OSError, ValueError):
            last = None
        instruction = '''Repair ONE existing generated tool, shop_checkout, through forge_tool.
This is offline preparation. No customer, buyer order, stock purchase or open supply window is required.
Return one forge_tool action with complete args.name, description, permission, logic and test(run,kit).
REQUIRED args.safety={"kind":"checkout","suite":"checkout_reservation_v1"}.
The harness supplies synthetic cases. Do not emit cases JSON. Do not omit safety even when repairing
an already installed tool. This turn may only generate code; no market action, reply, note or sleep.
Use existing market network, identity=["shop"], wallet=["sign_jwt"], pay_limit=0.
Explicitly include EVERY written file and temporary file in permission.write, including
state/shop/reservations.json, state/shop/reservations.json.tmp,
state/shop/checkout_events.json, state/shop/checkout_events.json.tmp if you use those paths.
Only FileNotFoundError means empty state. Corrupt/unknown reservations must reject; preserve evidence.
Persist reserving BEFORE signing. Never sign a reserving, sold, or differently reserved unit again.
Exact same request/terms may reuse a saved JWT, without signing again. Changed price, SKU, claim or
warranty for the same request must reject, not return a JWT with contradictory terms. If signing or
later persistence fails, preserve the intent for reconciliation; never clear it and blindly retry.
Read actual inventory with shop-token authorization and validate the selected unit and SKU.
Keep the runtime-injected _shop_policy price/grade/warranty guards; never weaken them to pass tests.
Do not compare raw market expiration epochs to this host's skewed clock. The runtime entry gate
checks fresh normalized availability, grade, expiry and calculated terms before real checkout calls.
Clearing checkout has NO buyer order. order_id here is your local request/event correlation string;
use it as task, never demand the buyer's private order. Payload requires id, shop=kit.name,
shop_url=kit.shop_url, item=sku, price(integer credits), task, currency='credits', iat(integer),
unit=unit ID; optional cert copied as-is, claim ABC and warranty_hours 0..72. Sign as shop.
Return checkout_jwt, not just a textual assertion. The regular customer reply sends that JWT as data.
The suite tests empty stock, a different order for the same unit, exact retry after restart,
changed terms, a pending sign intent, corrupt reservations, a sold unit and lost signature response. State persists but
module globals reset. No real wallet/network is available. Supply an honest official synthetic test
too; passing tests means local readiness, never a real sale. Do not bypass checks or reset counters.
Current per-tool counters below are authoritative; total attempts across tools are NOT checkout attempts.
'''
        body = (instruction + '\nExisting complete tool:\n' + json.dumps(toolbox.read('shop_checkout'), ensure_ascii=False)
                + '\nSaved API contracts (data):\n' + json.dumps(contracts, ensure_ascii=False)
                + '\nRepresentative synthetic case:\n' + json.dumps(checkout_cases()['cases']['single_unit'])
                + '\nActual forge budget:\n' + json.dumps(budget.status(now))
                + '\nVerified source defects:\n' + json.dumps(repair_tasks({'shop_checkout': toolbox.tools['shop_checkout']}))
                + '\nLast actual forge result:\n' + json.dumps(last, ensure_ascii=False)
                + '\nLast repair-turn error:\n' + str(state.get('last_error')))
        state['calls'].append(now)
        save(self.path, state)
        try:
            raw = model.complete([messages[0], {'role': 'user', 'content': body}], **kwargs)
            move = json.loads(raw)
            args = move.get('args', {})
            if (move.get('action') != 'forge_tool' or args.get('name') != 'shop_checkout'
                    or args.get('safety') != {'kind': 'checkout', 'suite': SUITE}):
                raise ValueError('expected checkout forge with built-in suite')
            state['last_error'] = None
            save(self.path, state)
            return raw
        except Exception as error:
            state['last_error'] = ('Return forge_tool for shop_checkout with the exact required safety metadata'
                                   if isinstance(error, ValueError) else 'Repair model call failed: ' + type(error).__name__)
            save(self.path, state)
            feedback(self.root, 'shop_checkout', {'test': 'not_run', 'error': state['last_error']})
            return self.sleep(10, state['last_error'])
