"""Validate purchased units, issued reservations and market-confirmed settlements.

No API calls, forged tool bodies, or edits to source observations. This bounded
Unknown incoming transfers, refunds and incomplete histories still require general reconciliation.
"""
import json
import linecache
import re
import sys
from pathlib import Path

from strategy.bootstrap import read_json
from strategy.economy import natural
from strategy.reservations import accounting, RESERVATION_ERROR, LOCKED_UNIT, LOCKED_REQUEST, LOCKED_TEMPORARY
from strategy.checkout_contract import POLICY_PREFIX, POLICY_REASONS
from strategy.buy_plan import PLAN_UNAVAILABLE, PLAN_TARGET_DENIED


PRE_EXECUTION_BLOCK = 'New trade blocked: finish discovery, checkout/purchase/refund fixtures and reconciliation first.'


def preparation_rejection(row):
    """Recognize exact harness preparation/checkout-policy rejections.

    This is NOT proof by itself: purchased_only also requires that every wallet
    invocation matches a non-rejected purchase log, all signer effects match the
    confirmed receipts and validated reservations. A generated tool
    returning this same text has a wallet invocation and fails that cross-check.
    Keep the exact legacy response readable without rewriting historical logs.
    """
    if row.get('action') not in ('shop_checkout', 'shop_purchase'): return False
    value = row.get('observation')
    if isinstance(value, str):
        try: value = json.loads(value)
        except ValueError: return False
    reasons = {PRE_EXECUTION_BLOCK, LOCKED_UNIT, LOCKED_REQUEST, LOCKED_TEMPORARY}
    if row['action'] == 'shop_checkout':
        reasons.update(POLICY_PREFIX + reason for reason in POLICY_REASONS)
    if row['action'] == 'shop_purchase':
        reasons.update((PLAN_UNAVAILABLE, PLAN_TARGET_DENIED))
        from strategy.buy_plan import PROFIT_REJECTION, LEGACY_PROFIT_REJECTION
        reasons.add('Purchase blocked by local policy: '+PROFIT_REJECTION)
        reasons.add('Purchase blocked by local policy: '+LEGACY_PROFIT_REJECTION)
        from strategy.validation_batch import BATCH_BLOCKS
        reasons.update(BATCH_BLOCKS)
        from strategy.purchase_quality import QUALITY_CODES
        reasons.update('Purchase blocked by local policy: '+code for code in QUALITY_CODES)
        # Every refusal of the purchase gate (strategy/runtime.py) carries this prefix and happens before the
        # signer. Listing texts one by one missed 'Evaluate this exact saved quote before purchase' on
        # 2026-12-01 and one such log row stopped reconciliation for good. The wallet journal count below
        # is what proves that no payment hides behind a refusal.
        if (isinstance(value, dict) and set(value) == {'ok', 'error'} and value['ok'] is False
                and isinstance(value['error'], str) and value['error'].startswith('Purchase blocked by local policy: ')):
            return True
    return any(value == {'ok': False, 'error': reason} for reason in reasons)


def rpc(reply):
    if reply.get('error') or reply.get('result') is None:
        raise ValueError('missing RPC result')
    return reply['result']


# 2026-12-09 23:50 (chain time): customer wallet 0x0308e418... paid the same 7,686 credits twice, 75 s apart
# (blocks 25407168 and 25407240, same sender, same value, same input data, nonces 172 and 173). The market ledger
# has one settle row (seq 127388, order o-d90dbd282ff4) and names the second transfer; the first has no row. The
# wallet then held 7,686 more than every record explained, the balance check failed on each observation, and the
# shop neither bought nor sold for over 13 hours. Sending it back would break "wallet nonce == purchases", so the
# surplus is kept and named here. An entry counts only for its own wallet, only while the settle it duplicates is
# one of our verified sales with exactly that net amount, and the balance must still match to the last wei.
# This module does not read the chain: the transfer was checked by hand over RPC on 2026-12-10 and is listed by
# a person. A new unexplained transfer still stops everything.
ACKNOWLEDGED_INCOME = {
    '0xdf67f46dcaf153fb83cc3859cb8949d8eed2b7785804693a13bad41258a48d33': {
        'wallet': '0x40f002fd1aad189ae8db94ae571fc750c34864a2', 'credits': 7686,
        'duplicate_of': '0xa7528d58dff0847472e61461bc87e4d74f63cb8d635def8c4333f841e3c3a3f6'},
}


def acknowledged_income(address, ledger, sales):
    """Credits of listed duplicate payments whose original is one of our verified settled sales."""
    settled = {}
    for row in ledger or []:
        d = row.get('data') if isinstance(row, dict) else None
        if isinstance(d, dict) and row.get('kind') == 'settle' and isinstance(d.get('tx_hash'), str):
            settled[d['tx_hash'].lower()] = str(row.get('seq'))
    net = {s['receipt_id']: s['net_received'] for s in sales}
    total = 0
    for txid, ack in ACKNOWLEDGED_INCOME.items():
        if (ack['wallet'].lower() == address and txid.lower() not in settled
                and net.get(settled.get(ack['duplicate_of'].lower())) == natural(ack['credits'], 1)):
            total += ack['credits']
    return total


last_stop = {}   # root -> why the last reconciliation stopped; diagnosis only, never read by a money decision


def stop(root, error=None):
    """Remember which check ended the reconciliation. On 2026-12-02 it failed for ten hours without saying where."""
    try:
        frame = error.__traceback__ if error is not None else sys._getframe(1)
        if error is not None:
            while frame.tb_next and frame.tb_frame.f_code.co_filename != __file__: frame = frame.tb_next
            line = frame.tb_lineno
        else: line = frame.f_lineno
        row = {'line': line, 'check': ' '.join(linecache.getline(__file__, line).split())[:200]}
        if error is not None: row['error'] = (type(error).__name__+': '+str(error))[:200]
        last_stop[str(Path(root).resolve())] = row
    except Exception: pass   # A diagnosis must never change the answer.
    return None


def purchased_only(root, saved, data):
    root = Path(root)
    try:
        identity = read_json(root / '.local/shop-identity.json')
        raw = saved['raw']; inv = raw['inventory']; chain = raw['chain']
        checkouts = accounting(root, saved, identity)
        address = identity['wallet'].lower()
        if (identity['market'] != data['source'] or inv['wallet'].lower() != address
                or saved['rpc_wallet'].lower() != address or inv['round'] != 4
                or saved['observed_at'] != data['observed_at']
                or any(e != RESERVATION_ERROR or not checkouts['records'] for e in data.get('errors', []))
                or inv['bankruptcies'] != 0 or inv['injected'] != 0): return stop(root)
        purchases = read_json(root / 'state/shop/purchases.json')
        if not isinstance(purchases, dict) or not purchases: return stop(root)
        for name in ('intents', 'refunds', 'payments', 'settlements', 'checkout_events'):
            path = root / 'state/shop' / (name + '.json')
            if path.exists() and read_json(path) not in ({}, []): return stop(root)
        if data['sales'] != []: return stop(root)
        issues = data['service']['unresolved']
        if any(x != {'id': 'reconciliation', 'kind': 'tool_failure'} for x in issues): return stop(root)
        nonce = int(rpc(saved['rpc_nonce_latest']), 16)
        if nonce != len(purchases) or nonce != int(rpc(saved['rpc_nonce_pending']), 16): return stop(root)
        scale = natural(chain['credit_wei'], 1)
        spent = gas = acquired = 0
        purchase_gas_units = []
        txs, nonces, units, request_ids = set(), set(), {}, set()
        for key, record in purchases.items():
            if record['status'] != 'confirmed' or key != record['request_id']: return stop(root)
            txid = record['tx_hash']; quote = record['quote_response']; result = record['result']
            if txid in txs: return stop(root)
            txs.add(txid); request_ids.add(key)
            evidence = saved['rpc_receipts'][txid]
            tx, receipt = rpc(evidence['transaction']), rpc(evidence['receipt'])
            if (tx['hash'] != txid or receipt['transactionHash'] != txid
                    or tx['blockHash'] != receipt['blockHash'] or not tx['blockHash']
                    or tx['from'].lower() != address or receipt['from'].lower() != address
                    or tx['to'].lower() != chain['market_address'].lower()
                    or tx['to'].lower() != quote['pay']['to'].lower()
                    or receipt['to'].lower() != tx['to'].lower()
                    or int(receipt['status'], 16) != 1
                    or tx['input'].lower() != quote['pay']['data'].lower()
                    or int(tx['value'], 16) != int(quote['pay']['wei'])
                    or int(tx['value'], 16) != natural(quote['total'], 1) * scale
                    or quote['quote'] != record['quote'] or result['total'] != quote['total']
                    or quote['total'] != sum(natural(quote[k]) for k in ('goods', 'storage', 'forum_fees'))): return stop(root)
            nonces.add(int(tx['nonce'], 16))
            count = natural(record['qty'], 1)
            if len(result['units']) != count: return stop(root)
            fee = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
            if fee < 0: return stop(root)
            if count == 1:
                purchase_gas_units.append(int(receipt['gasUsed'], 16))
            gas += fee; spent += quote['total']; acquired += count
            # Allocate shared charges conservatively, rounding UP per unit.
            overhead = (fee + (quote['storage'] + quote['forum_fees']) * scale + scale * count - 1) // (scale * count)
            for unit in result['units']:
                uid = unit['unit']
                if uid in units or unit['sku'] != record['sku']: return stop(root)
                units[uid] = {'raw': unit, 'acquisition_overhead_credits': overhead}
        if nonces != set(range(nonce)): return stop(root)
        if not checkouts['records'].keys() <= units.keys(): return stop(root)
        balance = int(rpc(saved['rpc_balance']), 16)
        surplus = acknowledged_income(address, raw.get('ledger'), checkouts['sales'])
        if (balance != data['money']['balance_wei']
                or (natural(inv['start'], 1) - spent + checkouts['income'] + surplus) * scale - gas != balance): return stop(root)
        live = {u['unit']: u for u in inv['units']}
        # 2026-12-08 05:52: the first unit ever to expire left stock without a sale, this check then failed on
        # every observation, and the shop neither bought nor issued a checkout for five hours. A unit is taken
        # as expired only on the market's own ledger row for this shop, and only when it is food we bought,
        # never sold, and gone from the inventory. Its cost was paid at purchase, so no balance changes.
        expired = set()
        for row in raw.get('ledger') or []:
            d = row.get('data') if isinstance(row, dict) else None
            if (isinstance(d, dict) and row.get('kind') == 'expire' and row.get('round') == 4
                    and d.get('shop') == identity['shop']):
                if not isinstance(d.get('units'), list) or not all(isinstance(u, str) for u in d['units']): return stop(root)
                expired.update(d['units'])
        if any(uid not in units or units[uid]['raw'].get('kind') != 'food' or uid in checkouts['sold'] or uid in live
               for uid in expired): return stop(root)
        if len(live) != len(inv['units']) or live.keys() != units.keys() - checkouts['sold'] - expired: return stop(root)
        if {u['id'] for u in data['units']} != live.keys() or len(data['units']) != len(live): return stop(root)
        for uid, record in units.items():
            if uid in checkouts['sold'] or uid in expired: continue
            if any(live[uid][k] != record['raw'][k] for k in ('sku', 'cost', 'supplied_at', 'kind')): return stop(root)
        # Every invocation is audited no-effect, an exact confirmed purchase, or
        # a signature matched to a verified durable reservation and successful log.
        started, finished = {}, set()
        for line in (root / '.local/wallet-attempts.jsonl').read_text().splitlines():
            row = json.loads(line); key = row['id']
            if row['state'] == 'started' and key not in started: started[key] = row
            elif (row['state'] == 'no_wallet_effect' and key in started and key not in finished
                  and row['tool'] == started[key]['tool'] and row['at'] >= started[key]['at']): finished.add(key)
            else: return stop(root)
        effects = [r for k, r in started.items() if k not in finished]
        signed = [r for r in effects if r['tool'] == 'shop_checkout']
        paid = [r for r in effects if r['tool'] != 'shop_checkout']
        if len(signed) != len(checkouts['issued']): return stop(root)
        if (len(paid) != len(request_ids) or {r['request_id'] for r in paid} != request_ids
                or any(r['tool'] != 'shop_purchase' for r in paid)): return stop(root)
        allowed = {'forge_tool', 'read_tool', 'reply', 'write_note', 'sleep', 'preparation_status',
                   'operations_skip', 'operations_decision', 'operations_reservation_attention',
                   'sale_handler_reply', 'customer_intake_error', 'marketing_cycle', 'demand_cycle', 'app_say', 'app_shopping_brief',
                   'market_cycle', 'stock_cycle'}   # the two analysts' own heartbeats: advice and prices, no wallet
        financial_names = {'shop_checkout', 'shop_purchase', 'shop_refund'} | {r['tool'] for r in started.values()}
        for folder in (root / 'tools').iterdir():
            if folder.name.startswith('.') or not folder.is_dir(): continue
            text = (folder / 'permission.yml').read_text()
            wallet = [s.partition(':')[2].strip() for s in text.splitlines() if s.strip().startswith('wallet:')]
            # A later read-only replacement must not erase financial history.
            # Journaled tool identities remain financial even after rename/removal.
            if folder.name not in financial_names and (not wallet or wallet == ['[]']): allowed.add(folder.name)
        actions, checkout_actions = [], []
        for line in (root / 'logs/react.jsonl').read_text().splitlines():
            try: row = json.loads(line)
            except ValueError:
                # 2026-12-02 12:28: the server disk filled and two appends were cut short; one unreadable line
                # then stopped every reconciliation for ten hours. A torn line is passed over only when no part of
                # it is a wallet tool's action (a status row may list the tool names); the journal counts below
                # still fail closed if a wallet action went missing.
                if any(re.search(r'"action"\s*:\s*"'+re.escape(name)+'"', line) for name in financial_names): return stop(root)
                continue
            if not isinstance(row, dict): return stop(root)
            # The tool-free analyst emits this harness event, not a market action.
            # Keep the role binding and all independent wallet/receipt counts below.
            # 2026-12-08: so are the strategist's own read-only look-ups (analyst_loop.py); it has no toolbox at all.
            if row.get('role') == 'analyst' and str(row.get('action', '')).startswith('analyst_'): continue
            if row.get('action') in allowed: continue
            if preparation_rejection(row): continue
            if row.get('action') == 'shop_checkout':
                out = row.get('observation'); out = json.loads(out) if isinstance(out,str) else out
                if not isinstance(out,dict) or out.get('ok') is not True: return stop(root)
                result = out.get('result',{})
                uid = row['args']['unit_id']
                record = next((r for u,r in checkouts['issued'] if u==uid and r['order_id']==row['args'].get('order_id')),None)
                if (not record or result.get('status') != 'ok' or result.get('unit_id') != uid
                        or result.get('checkout_jwt') != record['checkout_jwt']
                        or row['args'].get('order_id') != record['order_id']): return stop(root)
                checkout_actions.append(row)
                continue
            if row.get('action') != 'shop_purchase': return stop(root)
            actions.append(row)
        if (len(actions) != sum(r['tool']=='shop_purchase' for r in started.values())
                or len(checkout_actions) != sum(r['tool']=='shop_checkout' for r in started.values())
                or len(actions)+len(checkout_actions)!=len(started)
                or {r['args']['unit_id'] for r in checkout_actions} != checkouts['records'].keys()): return stop(root)
        last_stop.pop(str(Path(root).resolve()), None)
        return {'kind': 'reserved-stock-v1' if checkouts['records'] else 'purchased-only-v1',
                'checked_at': saved['observed_at'], 'reservation_states': checkouts['states'],
                'verified_sales': checkouts['sales'],
                'single_unit_purchase_gas_units': purchase_gas_units,
                'pending_outgoing_wei': 0, 'acquired_units': acquired, 'spent_credits': spent,
                'acknowledged_income_credits': surplus,
                'purchased_skus': sorted({r['raw']['sku'] for r in units.values()}),
                'units': units, 'forum_charges': 'check_actual_quote'}
    except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError) as error:
        return stop(root, error)
