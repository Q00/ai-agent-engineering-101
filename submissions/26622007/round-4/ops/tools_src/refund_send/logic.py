"""refund_send - refund stage 3 of 3 (pays): one transfer for one order, exactly the checked amount, then a record.

args {order, plan_id, tx_hash}. Needs the order's stage-1 and stage-2 lines in logs/refund-plans.jsonl from the last 30 minutes, on the
same payment transaction. Refuses when any refund line (sent or only intended) already names the order: an intent
without a tx_hash means a send whose outcome is unknown, so a person checks the chain before anything else is sent.
Before paying it reads the payment transaction again and pays its sender only. The cap is the order's own amount:
the stage-2 amount, never more than what reached our wallet (permission.pay_limit is a fixed ceiling on top).
Writes an intent line (with the nonce) before kit.pay and the tx_hash line after, in logs/sends.jsonl and
logs/refunds.jsonl.
Review r3 (48b2d94a): the last checks, the intent line, the transfer and the tx line run under an exclusive lock on
logs/refunds.jsonl, so two calls at once cannot both pay one payment: the second reads the first one's intent and
refuses. private_checkout settle holds the same lock shared from its refund check to its record, so a refund never
passes its last check while a settle of that payment is at the market. Under that lock, just
before paying, it reads the refund lines and (for an unsettled or owed plan) sales.jsonl and checkouts.jsonl's
'settled' events again, matching every order id of the plan (the order asked, our checkout order, the market order)
and the payment tx without case.
Review r5 (W-20261124-2007): C1 a settle whose answer was lost leaves no local record, so for an unsettled or owed
plan it also reads the market's sealed ledger again under the lock for every order id of the plan and pays only
when each answers 404/403 or 200 without a settle row (anything else refuses, nothing sent); I1 the lock opens
logs/refunds.jsonl without creating it, so settle (which cannot create it) always locks the same file: no file =
refuse, a person creates the empty file once.
"""
import fcntl
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

MARKET = 'https://market.ourolabs.ai'
RPC = 'https://rpc-testnet.maroo.io'
PLANS = 'logs/refund-plans.jsonl'
FRESH = 1800
PAY_CAP = 200000            # = permission.pay_limit in ops/install_tools.py; above it the kit refuses the transfer
WEI = 10 ** 15
LOCK_WAIT = 60              # seconds to wait for another refund_send or a settle at the market (private_checkout holds
                            # the lock shared through its market calls, POST up to 40 s), then refuse (nothing sent)


def _p(kit, path):
    """Test runs (forge) use logs/*.test.jsonl so a test never touches the real records."""
    return path.replace('.jsonl', '.test.jsonl') if kit.testing else path


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            return [x for x in (json.loads(l) for l in f if l.strip().startswith('{')) if isinstance(x, dict)]
    except (OSError, ValueError):
        return []


def rpc(kit, args, method, params):
    if kit.testing:
        return (args.get('_rpc') or {}).get(method, '0x0' if method == 'eth_getTransactionCount' else None)
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode()
    # rpc-testnet.maroo.io answers urllib's default user-agent with 403 (11/27); the same value as private_checkout
    req = urllib.request.Request(RPC, data=body, headers={'content-type': 'application/json', 'user-agent': 'ax-shop/1.0'})
    with urllib.request.urlopen(req, timeout=10) as r:
        out = json.loads(r.read().decode())
    if out.get('error'):
        raise RuntimeError(f"chain: {out['error']}")
    return out.get('result')


def _write(kit, line):
    for path in ('logs/sends.jsonl', 'logs/refunds.jsonl'):
        with open(_p(kit, path), 'a', encoding='utf-8') as f:
            f.write(json.dumps(line, separators=(',', ':')) + '\n')


def _norm(v):
    return str(v or '').strip().lower()


def _keys(order, p1):
    return {order} | _plan_keys(p1)


def _candidate_keys(kit, args, p1, tx):
    pay = list(args.get('_payments') or []) if kit.testing else _strict('logs/payments.jsonl')
    if pay is None:
        return None
    candidates = set(p1.get('candidate_orders') or [])
    if p1.get('kind') == 'owed' and p1.get('market_order'):
        candidates.add(str(p1['market_order']))
    return candidates | {
        str(row['order']) for row in pay if row.get('kind') == 'paid_unsettled'
        and row.get('order') and _norm(row.get('id')) == 'owed-' + tx
        and _norm(row.get('tx_hash')) == tx
    }


def _refund_rows(path, own):
    """Optional before the first transfer; corrupt, inaccessible or semantically damaged is not empty.
    own: the refunds.jsonl journal (every row there is a refund and must name an order or a payment)."""
    try:
        f = open(path, encoding='utf-8')
    except FileNotFoundError:
        return []
    with f:
        rows = []
        for line in f:
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError('refund journal row must be an object')
                if (own or row.get('purpose') == 'refund') and not any(
                        isinstance(row.get(k), str) and row[k].strip() for k in ('order', 'paid_tx')):
                    raise ValueError('refund journal row names neither an order nor a payment')
                rows.append(row)
        return rows


def _is_refund(row, own):
    """A supply send is the only row that is not a refund; a damaged row (no or odd purpose) naming our order counts."""
    return own or row.get('purpose') != 'supply'


def refund_seen(kit, keys, tx):
    """A refund line (sent or only intended) naming any order id of the plan, or the same payment tx in any case."""
    for own, name in ((True, 'logs/refunds.jsonl'), (False, 'logs/sends.jsonl')):
        for r in _refund_rows(_p(kit, name), own):
            if _is_refund(r, own) and (str(r.get('order')) in keys or (tx and _norm(r.get('paid_tx')) == tx)):
                return r
    return None


def seen_error(r):
    if r.get('tx_hash'):
        return {'ok': False, 'error': '이 주문은 이미 환불했습니다(주문당 1회)', 'tx_hash': r['tx_hash']}
    return {'ok': False, 'error': '이 주문의 환불 송금 결과가 불확실합니다. 다시 보내지 말고 체인에서 nonce와 영수증을 먼저 확인해야 합니다',
            'intent': r}


def _settlement_conflict(row, keys, tx, known_other):
    observed = _norm(row.get('tx_hash'))
    return observed == tx or (keys.intersection(str(row[k]) for k in ('order', 'checkout_order') if row.get(k))
                              and (not known_other or observed != known_other))


def settled_since(kit, args, keys, tx, known_other):
    sales = _strict(_p(kit, 'logs/sales.jsonl'))
    log = list(args.get('_checkouts') or []) if kit.testing else _strict('logs/checkouts.jsonl')
    if sales is None or log is None:
        return True
    sales += list(args.get('_sales') or []) if kit.testing else []
    return any(_settlement_conflict(r, keys, tx, known_other) for r in
               sales + [r for r in log if r.get('event') == 'settled'])


def sealed_settle_now(kit, args, keys, candidates, tx, known_other, allow_distinct):
    """Return (conflict, distinct tx); only an order-matched sealed row can add a new exception."""
    known = False
    for k in sorted(keys | candidates):
        if kit.testing:
            st, rows = (args.get('_sealed_now') or {}).get(k, (404, None))
        else:
            req = urllib.request.Request(MARKET + '/api/ledger/sealed?order=' + urllib.parse.quote(k),
                                         headers={'authorization': 'Bearer ' + kit.token('shop')})
            try:
                with urllib.request.urlopen(req, timeout=8) as r:
                    st, rows = r.status, json.loads(r.read().decode() or 'null')
            except urllib.error.HTTPError as e:
                st, rows = e.code, None
            except (urllib.error.URLError, OSError, ValueError):
                st, rows = 0, None
        if st == 403:
            continue
        if st == 404:
            known |= k in keys
            continue
        if st != 200 or not isinstance(rows, (list, type(None))):
            return None, known_other
        for r in rows or []:
            if not isinstance(r, dict):
                return None, known_other
            if r.get('kind') == 'settle':
                data = r.get('data')
                observed = _norm(data.get('tx_hash')) if isinstance(data, dict) else ''
                if (not isinstance(data, dict) or str(data.get('order')) != k
                        or not re.fullmatch(r'0x[0-9a-f]{64}', observed) or observed == tx):
                    return True, known_other
                if k not in keys:
                    # A look-up hint can find the selected payment, but a
                    # different payment here cannot prove a checkout link.
                    continue
                if not allow_distinct or (known_other and observed != known_other):
                    return True, known_other
                known_other = observed
        known |= k in keys
    return (False if known else None), known_other


def _strict(path):
    """review r7 M2: [] when the file is absent, None when it exists but cannot be read (the caller refuses); a
    half-written or bad line is skipped alone, never the whole file."""
    try:
        with open(path, encoding='utf-8') as f:
            raw = f.readlines()
    except FileNotFoundError:
        return []
    except OSError:
        return None
    out = []
    for l in raw:
        try:
            x = json.loads(l)
        except ValueError:
            continue
        if isinstance(x, dict):
            out.append(x)
    return out


def _settle_open(log, keys, tx, known_other=''):
    """A later answer closes only the same order and transaction."""
    pending = {}
    for r in log:
        o, t = str(r.get('order')), _norm(r.get('tx_hash'))
        if r.get('event') == 'settle_sent' and (t == tx or (o in keys and (not known_other or t != known_other))):
            pending[(o, t)] = r
        elif r.get('event') == 'settled' or (r.get('event') in ('unsettled', 'refused') and r.get('post') is True
                                            and not r.get('settled_before')):
            pending.pop((o, t), None)
    cutoff = time.time() - 1800
    return any(type(r.get('ts')) not in (int, float) or r['ts'] > cutoff for r in pending.values())


def settle_open(kit, args, keys, tx, known_other):
    log = list(args.get('_checkouts') or []) if kit.testing else _strict('logs/checkouts.jsonl')
    return log is None or _settle_open(log, keys, tx, known_other)


def _lock(kit, args):
    """Exclusive flock on refunds.jsonl (opened for append, never created: settle locks the same file read-only and
    cannot create it, review r5 I1); None if another call holds it, 'missing' when the file does not exist."""
    wait = args.get('_lock_wait', LOCK_WAIT) if kit.testing else LOCK_WAIT
    try:
        f = os.fdopen(os.open(_p(kit, 'logs/refunds.jsonl'), os.O_WRONLY | os.O_APPEND), 'a', encoding='utf-8')
    except FileNotFoundError:
        return 'missing'
    except OSError:
        return None
    end = time.time() + wait
    while True:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except BlockingIOError:
            if time.time() >= end:
                f.close()
                return None
            time.sleep(0.1)
        except OSError:                         # no flock on this file system: never pay without the lock
            f.close()
            return None


def recheck(kit, args, order, p1, known_other='', *, defer_settlement=False):
    """The refusals that must hold at the moment of paying; None when the refund may go."""
    tx, keys = _norm(p1.get('tx_hash')), _keys(order, p1)
    try:
        seen = refund_seen(kit, keys, tx)
    except (OSError, ValueError):
        return {'ok': False, 'error': '이전 환불 내역을 확인하지 못해 송금하지 않았습니다. 환불 기록을 확인한 뒤 1단계부터 다시 확인합니다.'}
    if seen:
        return seen_error(seen)
    if not defer_settlement and p1.get('kind') != 'settled' and settled_since(kit, args, keys, tx, known_other):
        return {'ok': False, 'error': '1·2단계 뒤에 이 주문이 정산됐습니다(sales.jsonl·checkouts.jsonl). 미정산 환불은 하지 않습니다. 1단계부터 다시 합니다'}
    if not defer_settlement and p1.get('kind') != 'settled' and settle_open(kit, args, keys, tx, known_other):
        return {'ok': False, 'error': '이 주문의 정산 요청 결과가 아직 확정되지 않았습니다(settle 응답 없음). 환불하지 않습니다. 같은 인자로 settle을 다시 불러 결과를 확정한 뒤 1단계부터 다시 합니다'}
    if p1.get('kind') == 'owed' and owed_changed(kit, args, p1):
        return {'ok': False, 'error': '1·2단계 뒤에 장부가 바뀌었습니다(미정산 입금 줄이 없거나 판매·환불·송금 기록이 생김). 환불하지 않고 1단계부터 다시 합니다'}
    return None


def payment_reclassified(kit, args, tx):
    pay = list(args.get('_payments') or []) if kit.testing else _strict('logs/payments.jsonl')
    return pay is None or any(
        r.get('kind') in ('sale', 'grant', 'sale_correction') and
        tx in (_norm(r.get('tx_hash')), _norm(r.get('corrected_tx'))) for r in pay
    )


def owed_changed(kit, args, p1):
    """balance-diff-rca-1127, review r1 I2: for an owed plan, read logs/payments.jsonl again just before paying. Refuse
    unless the owed-<tx> line is still the only line on that payment and no refund or transfer_out names its orders
    or went to the same payer after the payment (a hand refund, or a sale the ledger wrote since stage 1)."""
    pay = _lines('logs/payments.jsonl') if not kit.testing else args.get('_payments') or []
    tx = str(p1.get('tx_hash') or '').lower()
    on_tx = [e for e in pay if tx and tx in (str(e.get('tx_hash') or '').lower(), str(e.get('corrected_tx') or '').lower())]
    if len(on_tx) != 1 or on_tx[0].get('kind') != 'paid_unsettled' or on_tx[0].get('held_order'):
        return True
    e = on_tx[0]
    keys = {str(k) for k in (e.get('checkout_order'), e.get('order'), p1.get('checkout_order'), p1.get('market_order')) if k}
    who = {str(e.get(k) or '').lower() for k in ('payer', 'counterparty')} - {''}
    t0 = e.get('ts') if type(e.get('ts')) in (int, float) else 0
    for x in pay:
        if x.get('kind') not in ('refund', 'transfer_out'):
            continue
        named = x.get('orders_of_payer') if isinstance(x.get('orders_of_payer'), list) else []
        if str(x.get('order')) in keys or str(x.get('said_order')) in keys or keys & {str(o) for o in named}:
            return True
        ts = x.get('ts')
        if str(x.get('counterparty') or '').lower() in who and (type(ts) not in (int, float) or ts >= t0):
            return True
    return False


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


def _pair(f, order, plan_id, tx):
    rows = _load_plans(f)
    p1 = _latest(rows, order, plan_id, tx)
    p2 = next((p for p in reversed(rows) if p.get('stage') == 2 and p.get('order') == order
               and p.get('plan_id') == plan_id), None)
    if (p1 and p2 and _norm(p2.get('tx_hash')) == tx and p2.get('kind') == p1.get('kind')
            and type(p2.get('ts')) in (int, float) and p2['ts'] >= p1['ts']):
        return p1, p2
    return None


def run(args, kit):
    order = str(args.get('order') or '').strip()
    plan_id, paid_tx = args.get('plan_id'), _norm(args.get('tx_hash'))
    path = _p(kit, PLANS)
    retry = {'ok': False, 'error': '1·2단계 확인이 없거나 서로 다릅니다. 1단계부터 다시 확인합니다.'}
    try:
        with open(path, encoding='utf-8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            pair = _pair(f, order, plan_id, paid_tx)
    except (OSError, ValueError):
        return retry
    if not pair:
        return retry
    p1, p2 = pair
    unsettled = p1['kind'] == 'unsettled'
    early = recheck(kit, args, order, p1, defer_settlement=unsettled)
    if early:
        return early
    amount, to = p2.get('amount'), str(p2.get('to') or '')
    if type(amount) is not int or amount <= 0:
        return {'ok': False, 'error': '환불 금액이 올바르지 않습니다'}
    # the cap is this order's own amount: stage 1's (REFUND_BASIS there) for a settled sale, what reached us otherwise
    cap = p1.get('amount') if p1['kind'] == 'settled' else p2.get('value_credits', 0)
    if amount != cap:
        return {'ok': False, 'error': '환불 금액이 이 주문의 상한(1단계 금액·받은 금액)과 다릅니다', 'cap': cap}
    if amount > PAY_CAP:
        return {'ok': False, 'error': f'환불 금액이 도구 한 번의 송금 한도({PAY_CAP})를 넘습니다. 사람이 처리합니다', 'amount': amount}
    tx = rpc(kit, args, 'eth_getTransactionByHash', [p2['tx_hash']])
    if not isinstance(tx, dict) or str(tx.get('from') or '').lower() != to.lower() \
            or str(tx.get('to') or '').lower() != kit.address('shop').lower():
        return {'ok': False, 'error': '결제 트랜잭션을 다시 읽어 보니 2단계 결과와 다릅니다'}
    lock = _lock(kit, args)
    if lock == 'missing':
        return {'ok': False, 'error': 'logs/refunds.jsonl이 없습니다. 보내지 않았습니다. 사람이 빈 파일을 한 번 만든 뒤 다시 호출합니다'}
    if lock is None:
        return {'ok': False, 'error': '다른 환불 송금이 진행 중입니다. 보내지 않았습니다. 잠시 뒤 같은 주문으로 다시 호출합니다'}
    try:
        # Freeze the plan through the intent and send, ordered after the refund lock.
        # Stage 1/2 only take the plan lock, and never hold it while waiting on RPC.
        try:
            journal = open(path, encoding='utf-8')
        except OSError:
            return retry
        with journal:
            try:
                fcntl.flock(journal.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
                if _pair(journal, order, plan_id, paid_tx) != pair:
                    return retry
            except (OSError, ValueError):
                return retry
            # For an unsettled plan, reconcile local conflicts only after reading fresh sealed attribution.
            late = recheck(kit, args, order, p1, defer_settlement=unsettled)
            if late:
                return late
            if p1.get('kind') != 'settled':
                known_other = _norm(p1.get('known_other_tx')) if unsettled else ''
                keys = _keys(order, p1)
                candidates = _candidate_keys(kit, args, p1, paid_tx)
                if candidates is None:
                    return retry
                sealed, known_other = sealed_settle_now(kit, args, keys, candidates, paid_tx, known_other, unsettled)
                # Owed plans also need their verified-ID local check after the
                # market reads; candidate evidence never changes local attribution.
                if sealed is None:
                    return {'ok': False, 'error': '봉인 장부를 지금 다시 읽지 못했습니다. 보내지 않았습니다. 잠시 뒤 같은 주문으로 다시 호출합니다'}
                if sealed:
                    return {'ok': False, 'error': '1·2단계 뒤에 시장 봉인 장부에 이 주문의 정산이 생겼습니다(응답을 잃은 settle). 미정산 환불은 하지 않습니다. settle을 다시 불러 판매를 기록합니다'}
                late = recheck(kit, args, order, p1, known_other)
                if late:
                    return late
            nonce = int(rpc(kit, args, 'eth_getTransactionCount', [kit.address('shop'), 'pending']), 16)
            if p1['kind'] != 'settled':
                # A buyer settling directly at the market need not change our
                # local candidate IDs. Read the market again after the nonce wait.
                sealed, known_other = sealed_settle_now(
                    kit, args, keys, candidates, paid_tx, known_other, unsettled)
                if sealed is not False:
                    return {'ok': False, 'error': '정산 여부를 다시 확인해야 해 송금하지 않았습니다. 1단계부터 다시 확인합니다.'}
            # The ledger sync is independent of private_checkout's refund lock.
            # Read it after network waits, immediately before recording the intent.
            if p1['kind'] != 'settled' and (payment_reclassified(kit, args, paid_tx) or
                    _candidate_keys(kit, args, p1, paid_tx) != candidates or
                    settled_since(kit, args, keys, paid_tx, known_other)):
                return {'ok': False, 'error': '결제 기록이 바뀌었거나 확인할 수 없습니다. 송금하지 않았습니다. 1단계부터 다시 확인합니다.'}
            final = recheck(kit, args, order, p1, known_other if p1['kind'] != 'settled' else '')
            if final:
                return final
            # A newer stage 1 that could not wait for the shared lock appends its invalidation without it: read the
            # plan once more, from the start of the file, immediately before the intent is recorded.
            try:
                journal.seek(0)
                if _pair(journal, order, plan_id, paid_tx) != pair:
                    return retry
            except (OSError, ValueError):
                return retry
            if time.time() - p1['ts'] > FRESH:
                return retry
            if kit.testing:
                return {'ok': False, 'error': 'testing mode: no refund sent', 'would_send': {'to': to, 'amount': amount}}
            base = {'purpose': 'refund', 'order': order, 'paid_tx': p2['tx_hash'], 'to': to, 'amount': amount, 'kind': p1['kind'],
                    'basis': p1.get('basis')}
            _write(kit, dict(base, ts=int(time.time()), nonce=nonce))
            # The two intent appends can stall long enough for a newer stage 1 to invalidate without the lock: read the
            # plan once more after them. Nothing is sent, and the intent line stays, so retries see an uncertain send
            # (a person checks the chain) and never reuse the invalidated plan.
            try:
                journal.seek(0)
                if _pair(journal, order, plan_id, paid_tx) != pair:
                    return {'ok': False, 'error': '송금 직전에 계획이 바뀌었거나 만료돼 송금하지 않았습니다. 송금 의도 기록은 남았으니 체인에서 nonce를 확인한 뒤 사람이 처리합니다'}
            except (OSError, ValueError):
                return {'ok': False, 'error': '송금 직전 계획을 다시 읽지 못해 송금하지 않았습니다. 송금 의도 기록은 남았으니 체인에서 nonce를 확인한 뒤 사람이 처리합니다'}
            sent = kit.pay(to, amount * WEI, '0x', role='shop')     # still under the lock: one refund transfer at a time
            txid = sent if isinstance(sent, str) else str(sent)
            _write(kit, dict(base, ts=int(time.time()), tx_hash=txid))
    finally:
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        lock.close()
    return {'ok': True, 'order': order, 'to': to, 'amount': amount, 'tx_hash': txid}
