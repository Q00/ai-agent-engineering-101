"""refund_check_payer - refund stage 2 of 3 (read only): who paid this order, and how much reached our wallet?

args {order, plan_id, tx_hash}. Takes the order's stage-1 line from logs/refund-plans.jsonl (30 minutes at most), reads the payment
transaction on the Maroo chain and writes one stage-2 line: the refund goes to the transaction's sender, never to an
address someone names. Checks: the transaction succeeded, it paid our shop wallet, and
  settled   the value is exactly the stage-1 net amount (the buyer pays the shop price - shop fee on chain)
  unsettled its data is the checkout hash we issued for this order; the refund is the value that reached us
  owed      as unsettled, and the sender and the value are the ledger's owed-<tx> line (balance-diff-rca-1127)
"""
import fcntl
import json
import time
import urllib.request

RPC = 'https://rpc-testnet.maroo.io'
PLANS = 'logs/refund-plans.jsonl'
FRESH = 1800
WEI = 10 ** 15


def _p(kit, path):
    """Test runs (forge) use logs/*.test.jsonl so a test never touches the real records."""
    return path.replace('.jsonl', '.test.jsonl') if kit.testing else path


def _norm(value):
    return str(value or '').strip().lower()


def _plan_keys(row):
    fields = ('order', 'checkout_order')
    if row.get('kind') != 'owed':
        fields += ('market_order',)
    # Older owed rows used market_order for a payer/time guess, not an alias.
    return {str(row[k]) for k in fields if row.get(k)} | set(row.get('alias_orders') or [])


def _latest(rows, order, plan_id, tx):
    p = next((r for r in reversed(rows) if r.get('stage') == 1 and r.get('order') == order), None)
    if not p or not plan_id or p.get('plan_id') != plan_id or not tx or _norm(p.get('tx_hash')) != tx:
        return None
    if next((r for r in reversed(rows) if r.get('stage') == 1 and _plan_keys(p) & _plan_keys(r)), None) is not p:
        return None
    ts = p.get('ts')
    if type(ts) not in (int, float):
        return None
    age = time.time() - ts
    return p if 0 <= age <= FRESH else None


def _load_plans(f):
    f.seek(0)
    rows = []
    for line in f:
        if line.strip():
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError('plan journal row must be an object')
            rows.append(row)
    return rows


def rpc(kit, args, method, params):
    if kit.testing:
        return (args.get('_rpc') or {}).get(method)
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode()
    # rpc-testnet.maroo.io answers urllib's default user-agent with 403 (11/27); the same value as private_checkout
    req = urllib.request.Request(RPC, data=body, headers={'content-type': 'application/json', 'user-agent': 'ax-shop/1.0'})
    with urllib.request.urlopen(req, timeout=10) as r:
        out = json.loads(r.read().decode())
    if out.get('error'):
        raise RuntimeError(f"chain: {out['error']}")
    return out.get('result')


def run(args, kit):
    order = str(args.get('order') or '').strip()
    plan_id, tx_hash = args.get('plan_id'), _norm(args.get('tx_hash'))
    path = _p(kit, PLANS)
    retry = {'ok': False, 'error': '환불 계획을 확인할 수 없습니다. 1단계부터 다시 확인합니다.'}
    try:
        with open(path, encoding='utf-8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            p1 = _latest(_load_plans(f), order, plan_id, tx_hash)
    except (OSError, ValueError):
        return retry
    if not p1:
        return retry
    tx_hash = p1['tx_hash']
    tx = rpc(kit, args, 'eth_getTransactionByHash', [tx_hash])
    receipt = rpc(kit, args, 'eth_getTransactionReceipt', [tx_hash])
    if not isinstance(tx, dict) or not isinstance(receipt, dict):
        return {'ok': False, 'error': '결제 트랜잭션을 체인에서 찾지 못했습니다'}
    if int(str(receipt.get('status', '0x0')), 16) != 1:
        return {'ok': False, 'error': '결제 트랜잭션이 실패한 거래입니다'}
    shop = kit.address('shop').lower()
    if str(tx.get('to') or '').lower() != shop:
        return {'ok': False, 'error': '이 결제는 우리 가게 지갑으로 온 돈이 아닙니다'}
    value = int(str(tx.get('value', '0x0')), 16)
    if value % WEI:
        return {'ok': False, 'error': '결제 금액이 크레딧 단위가 아닙니다'}
    payer = str(tx.get('from') or '')
    if len(payer) != 42 or not payer.startswith('0x') or payer.lower() == shop:
        return {'ok': False, 'error': '결제 보낸 주소를 확인할 수 없습니다'}
    if p1['kind'] == 'settled':
        net = p1['gross'] - p1['shop_fee']          # the buyer pays the shop price - shop fee on chain, whatever the basis
        if value != net * WEI:
            return {'ok': False, 'error': '체인 결제액이 판매 기록의 실수령액과 다릅니다', 'chain': value // WEI, 'ledger_net': net}
        amount = p1['amount']
    else:
        data = str(tx.get('input') or tx.get('data') or '').lower()
        if data != '0x' + str(p1['digest_hex']).lower():
            return {'ok': False, 'error': '이 결제는 우리가 이 주문에 낸 결제서를 가리키지 않습니다'}
        if p1['kind'] == 'owed' and payer.lower() != str(p1.get('payer') or '').lower():
            return {'ok': False, 'error': '체인 결제의 보낸 주소가 장부 미정산 입금 줄의 주소와 다릅니다'}
        if p1['kind'] == 'owed' and value != (p1.get('amount') or 0) * WEI:
            return {'ok': False, 'error': '체인 결제 금액이 장부 미정산 입금 금액과 다릅니다', 'chain': value // WEI,
                    'ledger': p1.get('amount')}
        amount = value // WEI
    if amount <= 0:
        return {'ok': False, 'error': '환불할 금액이 없습니다'}
    plan = {'stage': 2, 'order': order, 'plan_id': plan_id, 'ts': int(time.time()), 'tx_hash': tx_hash,
            'to': payer, 'amount': amount, 'kind': p1['kind'], 'value_credits': value // WEI}
    try:
        with open(path, 'a+', encoding='utf-8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            if not _latest(_load_plans(f), order, plan_id, _norm(tx_hash)):
                return retry
            f.write(json.dumps(plan, separators=(',', ':')) + '\n')
    except (OSError, ValueError):
        return retry
    return {'ok': True, 'plan': plan, 'next': 'refund_send',
            'next_args': {'order': order, 'plan_id': plan_id, 'tx_hash': tx_hash}}
