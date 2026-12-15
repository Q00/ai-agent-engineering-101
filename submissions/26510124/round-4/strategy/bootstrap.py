"""Validate first-trade observations without constructing a market API tool.

The agent must obtain current RPC nonces. Empty files alone never prove no trade.
An actual wallet invocation permanently ends this narrowly defined bootstrap path.
"""
import json
import math
from pathlib import Path


def read_json(path):
    if path.stat().st_size > 2_000_000: raise ValueError('oversized observation')
    return json.loads(path.read_text())


def rpc_zero(value):
    return (isinstance(value, dict) and not value.get('error')
            and isinstance(value.get('result'), str) and value['result'].startswith('0x')
            and int(value['result'], 16) == 0)


def harmless_wallet_calls(path):
    """Every attempt must have a durable, signer-verified no-effect completion."""
    if not path.exists(): return []
    started, completed = {}, {}
    with path.open() as stream:
        for line in stream:
            row = json.loads(line)
            key = row['id']
            if row['state'] == 'started' and key not in started:
                started[key] = row
            elif row['state'] == 'no_wallet_effect' and key in started and key not in completed:
                completed[key] = row
            else: raise ValueError('unreconciled wallet attempt')
    if started.keys() != completed.keys(): raise ValueError('unfinished wallet attempt')
    ranges = []
    for key, begin in started.items():
        end = completed[key]
        if end['tool'] != begin['tool'] or end['at'] < begin['at']:
            raise ValueError('invalid wallet audit')
        ranges.append((begin['tool'], math.floor(begin['at']), math.ceil(end['at']) + 1))
    return ranges


def first_trade(root, saved, data):
    """Return a proof summary or None; do not modify source files or RPC replies."""
    root = Path(root)
    try:
        identity = read_json(root / '.local/shop-identity.json')
        raw = saved['raw']; inv, chain = raw['inventory'], raw['chain']
        address = identity['wallet'].lower()
        if (identity['market'] != data['source'] or inv['wallet'].lower() != address
                or saved['rpc_wallet'].lower() != address or inv['round'] != 4
                or saved['observed_at'] != data['observed_at']): return None
        if not rpc_zero(saved['rpc_nonce_latest']) or not rpc_zero(saved['rpc_nonce_pending']): return None
        if (type(inv['start']) is not int or inv['start'] <= 0 or inv['units'] != []
                or inv.get('bankruptcies') != 0 or inv.get('injected') != 0): return None
        if (type(chain['credit_wei']) is not int or chain['credit_wei'] <= 0
                or data['money']['balance_wei'] != inv['start'] * chain['credit_wei']
                or inv['balance'] != inv['start']): return None
        harmless = harmless_wallet_calls(root / '.local/wallet-attempts.jsonl')
        for name in ('intents', 'purchases', 'refunds', 'payments', 'settlements', 'reservations', 'checkout_events'):
            path = root / 'state/shop' / (name + '.json')
            if path.exists() and read_json(path) not in ({}, []): return None
        # Check old deployments too. The current logger pre-records wallet calls,
        # while historical calls are in react.jsonl. Unknown actions fail closed.
        allowed = {'forge_tool', 'read_tool', 'reply', 'write_note', 'sleep', 'preparation_status',
                   'operations_skip', 'operations_decision', 'app_say', 'app_shopping_brief'}
        for folder in (root / 'tools').iterdir():
            if folder.name.startswith('.') or not folder.is_dir(): continue
            text = (folder / 'permission.yml').read_text()
            wallet = [s.partition(':')[2].strip() for s in text.splitlines() if s.strip().startswith('wallet:')]
            if not wallet or wallet == ['[]']: allowed.add(folder.name)
        count = 0
        with (root / 'logs/react.jsonl').open() as stream:
            for line in stream:
                if not line.strip(): continue
                row = json.loads(line)
                if row.get('action') not in allowed:
                    if not any(row.get('action') == name and start <= row.get('ts', -1) <= end
                               for name, start, end in harmless): return None
                count += 1
        if count == 0: return None
        issues = data['service']['unresolved']
        if any(x != {'id': 'reconciliation', 'kind': 'tool_failure'} for x in issues): return None
        if data.get('sales') != []: return None
        return {'kind': 'first-trade-v1', 'checked_at': saved['observed_at'], 'wallet': identity['wallet'],
                'latest_nonce': 0, 'pending_nonce': 0, 'historical_actions_checked': count,
                'forum_charges': 'check_actual_quote'}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return None


def unpaid_charges(data):
    """Unknown forum charges are deferred to an all-in quote, never set to zero."""
    from strategy.economy import natural
    storage = natural(data['storage_due_credits'])
    forum = data.get('forum_due_credits')
    if forum is None and (data.get('bootstrap', {}).get('kind') == 'first-trade-v1'
                         or data.get('purchase_reconciliation', {}).get('kind') in ('purchased-only-v1','reserved-stock-v1')):
        return storage
    return storage + natural(forum)


BOOTSTRAP_GUIDE = """First-trade repair, not an instruction to fabricate empty history:
The current shop_evidence hardcodes complete=False and four financial fields to None. Replace that
stub. The harness can verify an unused shop wallet without demanding nonexistent purchase receipts:
add eth_getTransactionCount(kit.address('shop'), 'latest') and the same call with 'pending' to the
existing RPC reader. Save the untouched JSON-RPC replies as top-level rpc_nonce_latest and
rpc_nonce_pending in state/shop/evidence_raw.json, plus rpc_wallet=kit.address('shop'), using the
SAME observed_at as evidence.json. RPC failures remain explicit errors. Test both zero and nonzero
nonces with fixtures. Do not claim nonce=0 merely because a file or response is missing.
The harness checks identity, both zero nonces, unchanged initial balance, zero stock, no bankruptcy,
no financial state and no historical wallet calls. Only if ALL match does it supply zero lifetime
purchases/pending outgoing and resolve the specific placeholder incident id=reconciliation.
It NEVER zeroes forum debt: quote.total must include quote.goods+quote.storage+quote.forum_fees.
The first real signer invocation durably disables this exception, even if the tool times out.
A tool rejected before any signer invocation may retry after its capability is safely revoked. Afterwards,
use confirmed supply receipts and the paginated ledger plus chain receipts to reconcile real history.
The public ledger uses ?after=<seq>, up to 500 rows, then continue from the last seq until empty;
after=-500 gives recent public sales for demand, NOT complete accounting history.
Do not wait or write another note saying history is unavailable: implement and CALL the nonce reader.
"""
