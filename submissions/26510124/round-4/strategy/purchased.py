"""Validate the purchased-but-never-offered phase from saved, independent evidence.

No API calls, forged tool bodies, or edits to source observations. This bounded
proof ends at the first checkout/refund; general accounting remains the reader's job.
"""
import json
from pathlib import Path

from strategy.bootstrap import read_json
from strategy.economy import natural


PRE_EXECUTION_BLOCK = 'New trade blocked: finish discovery, checkout/purchase/refund fixtures and reconciliation first.'


def preparation_rejection(row):
    """Recognize only the harness's pre-dispatch preparation gate.

    This is NOT proof by itself: purchased_only also requires that every wallet
    invocation matches a non-rejected purchase log, all signer effects match the
    confirmed receipts, and there are no reservations/orders. A generated tool
    returning this same text has a wallet invocation and fails that cross-check.
    Keep the exact legacy response readable without rewriting historical logs.
    """
    if row.get('action') not in ('shop_checkout', 'shop_purchase'): return False
    value = row.get('observation')
    if isinstance(value, str):
        try: value = json.loads(value)
        except ValueError: return False
    return value == {'ok': False, 'error': PRE_EXECUTION_BLOCK}


def rpc(reply):
    if reply.get('error') or reply.get('result') is None:
        raise ValueError('missing RPC result')
    return reply['result']


def purchased_only(root, saved, data):
    root = Path(root)
    try:
        identity = read_json(root / '.local/shop-identity.json')
        raw = saved['raw']; inv = raw['inventory']; chain = raw['chain']
        address = identity['wallet'].lower()
        if (identity['market'] != data['source'] or inv['wallet'].lower() != address
                or saved['rpc_wallet'].lower() != address or inv['round'] != 4
                or saved['observed_at'] != data['observed_at'] or data.get('errors')
                or inv['bankruptcies'] != 0 or inv['injected'] != 0): return None
        purchases = read_json(root / 'state/shop/purchases.json')
        if not isinstance(purchases, dict) or not purchases: return None
        for name in ('intents', 'refunds', 'payments', 'settlements', 'reservations', 'checkout_events'):
            path = root / 'state/shop' / (name + '.json')
            if path.exists() and read_json(path) not in ({}, []): return None
        if data['sales'] != []: return None
        issues = data['service']['unresolved']
        if any(x != {'id': 'reconciliation', 'kind': 'tool_failure'} for x in issues): return None
        nonce = int(rpc(saved['rpc_nonce_latest']), 16)
        if nonce != len(purchases) or nonce != int(rpc(saved['rpc_nonce_pending']), 16): return None
        scale = natural(chain['credit_wei'], 1)
        spent = gas = acquired = 0
        txs, nonces, units, request_ids = set(), set(), {}, set()
        for key, record in purchases.items():
            if record['status'] != 'confirmed' or key != record['request_id']: return None
            txid = record['tx_hash']; quote = record['quote_response']; result = record['result']
            if txid in txs: return None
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
                    or quote['total'] != sum(natural(quote[k]) for k in ('goods', 'storage', 'forum_fees'))): return None
            nonces.add(int(tx['nonce'], 16))
            count = natural(record['qty'], 1)
            if len(result['units']) != count: return None
            fee = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
            if fee < 0: return None
            gas += fee; spent += quote['total']; acquired += count
            # Allocate shared charges conservatively, rounding UP per unit.
            overhead = (fee + (quote['storage'] + quote['forum_fees']) * scale + scale * count - 1) // (scale * count)
            for unit in result['units']:
                uid = unit['unit']
                if uid in units or unit['sku'] != record['sku']: return None
                units[uid] = {'raw': unit, 'acquisition_overhead_credits': overhead}
        if nonces != set(range(nonce)): return None
        balance = int(rpc(saved['rpc_balance']), 16)
        if (balance != data['money']['balance_wei']
                or natural(inv['start'], 1) * scale - spent * scale - gas != balance): return None
        live = {u['unit']: u for u in inv['units']}
        if len(live) != len(inv['units']) or live.keys() != units.keys(): return None
        for uid, record in units.items():
            if any(live[uid][k] != record['raw'][k] for k in ('sku', 'cost', 'supplied_at', 'kind')): return None
        # Every signer attempt is either audited no-effect, or this exact settled
        # supply request. Unknown/unfinished attempts and checkout signatures fail.
        started, finished = {}, set()
        for line in (root / '.local/wallet-attempts.jsonl').read_text().splitlines():
            row = json.loads(line); key = row['id']
            if row['state'] == 'started' and key not in started: started[key] = row
            elif (row['state'] == 'no_wallet_effect' and key in started and key not in finished
                  and row['tool'] == started[key]['tool'] and row['at'] >= started[key]['at']): finished.add(key)
            else: return None
        paid = [r for k, r in started.items() if k not in finished]
        if (len(paid) != len(request_ids) or {r['request_id'] for r in paid} != request_ids
                or any(r['tool'] != 'shop_purchase' for r in paid)): return None
        allowed = {'forge_tool', 'read_tool', 'reply', 'write_note', 'sleep', 'preparation_status',
                   'operations_skip', 'operations_decision', 'marketing_cycle', 'demand_cycle', 'app_say', 'app_shopping_brief'}
        for folder in (root / 'tools').iterdir():
            if folder.name.startswith('.') or not folder.is_dir(): continue
            text = (folder / 'permission.yml').read_text()
            wallet = [s.partition(':')[2].strip() for s in text.splitlines() if s.strip().startswith('wallet:')]
            if not wallet or wallet == ['[]']: allowed.add(folder.name)
        actions = []
        for line in (root / 'logs/react.jsonl').read_text().splitlines():
            row = json.loads(line)
            if row.get('action') in allowed: continue
            if preparation_rejection(row): continue
            if row.get('action') != 'shop_purchase': return None
            actions.append(row)
        if len(actions) != len(started): return None
        return {'kind': 'purchased-only-v1', 'checked_at': saved['observed_at'],
                'pending_outgoing_wei': 0, 'acquired_units': acquired, 'spent_credits': spent,
                'purchased_skus': sorted({r['raw']['sku'] for r in units.values()}),
                'units': units, 'forum_charges': 'check_actual_quote'}
    except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return None
