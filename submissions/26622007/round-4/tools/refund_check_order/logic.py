"""refund_check_order - refund stage 1 of 3 (read only): is this order ours, broken in warranty, and not refunded yet?

args {order, tx_hash?}. Reads the market's ledger (sealed entry for our sealed sales, the public rows otherwise) and our own
logs; writes one stage-1 line to logs/refund-plans.jsonl. Two cases:
  settled   our settle + a broken row for the same order, hours_after_sale <= warranty_hours
  unsettled the customer paid us on chain but /api/settle refused (our private_checkout logged it in logs/checkouts.jsonl)
  owed      the customer paid our checkout on chain and never called /api/settle (no unsettled record): the ledger's
            inflow scan wrote it as paid_unsettled (owed-<tx>) in logs/payments.jsonl (balance-diff-rca-1127)
The amount is the shop's net receipt (REFUND_BASIS): what reached our wallet, settle amount minus the shop's sale fee.
Stage 2 (refund_check_payer) reads the payer from the chain; stage 3 (refund_send) pays once.
"""
import fcntl
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE = 'https://market.ourolabs.ai'
REFUND_BASIS = 'net'        # 'net' = settle amount - shop fee (13주차 리허설 선례), 'gross' = settle amount
                            # (ax-price-ceiling: price_ceiling.py REFUND_BASIS models the same refund; change both)
PAGES = 6                   # public rows only: at most 6 pages of 500 after the settle row, 1.1 s apart
PLANS = 'logs/refund-plans.jsonl'
SALE_SYNC_WAIT = 900        # s: survey-fix-1208 P3, a paid sealed checkout's sale line comes from payment_ledger's
                            # 10-min cron (recover_sealed); until then the payment is told as pending, not as no record


def _p(kit, path):
    """Test runs (forge) use logs/*.test.jsonl so a test never touches the real records."""
    return path.replace('.jsonl', '.test.jsonl') if kit.testing else path


def _get(kit, path, auth=False):
    req = urllib.request.Request(BASE + path, headers={'authorization': 'Bearer ' + kit.token('shop')} if auth else {})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.status, json.loads(r.read().decode() or 'null')
    except urllib.error.HTTPError as e:
        return e.code, None
    except (urllib.error.URLError, OSError, ValueError):
        return 0, None


def _lines(path):
    """Optional before first write; torn, non-dict, or unreadable journal raises (fail closed)."""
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
                    raise ValueError('journal row must be an object')
                rows.append(row)
        return rows


def _sale_orders(row):
    return {str(row[k]) for k in ('order', 'checkout_order') if row.get(k)}


def _num(v):
    return v if type(v) in (int, float) else None


def refund_amount(amount, shop_fee):
    return amount - shop_fee if REFUND_BASIS == 'net' else amount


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


def already(kit, order, paid_tx=None):
    """A refund line (sent or only intended) for this order (or any aliased order), or for the same payment.
    A journal that cannot be read raises: the caller hands the case to the operator instead of calling it clean."""
    keys = {order} if isinstance(order, str) else {str(x) for x in order if x}
    for own, name in ((True, 'logs/refunds.jsonl'), (False, 'logs/sends.jsonl')):
        for r in _refund_rows(_p(kit, name), own):
            if _is_refund(r, own) and (str(r.get('order')) in keys or
                                       (paid_tx and str(r.get('paid_tx') or '').lower() == str(paid_tx).lower())):
                return r
    return None


def sealed_rows(kit, args, order):
    if kit.testing:
        if isinstance(args.get('_sealed_by'), dict):            # per market order (alias tests)
            got = args['_sealed_by'].get(order)
            return (200, got) if got else (404, None)
        return args.get('_sealed_status', 200 if args.get('_sealed') else 404), args.get('_sealed')
    return _get(kit, '/api/ledger/sealed?order=' + urllib.parse.quote(order), auth=True)


def public_rows(kit, args, after):
    if kit.testing:
        return [r for r in args.get('_ledger') or [] if r.get('seq', 0) > after][:500]
    st, rows = _get(kit, f'/api/ledger?after={int(after)}')
    if st != 200 or not isinstance(rows, list):
        raise RuntimeError(f'ledger unreadable ({st})')
    return rows


def from_public(kit, args, order):
    """Our sale record names the settle row (ledger seq); the broken row comes after it."""
    sale = next((s for s in reversed(_lines('logs/sales.jsonl') if not kit.testing else args.get('_sales') or [])
                 if str(s.get('order')) == order), None)
    if not sale or type(sale.get('ledger')) is not int:
        return None, None
    settle, broken, after = None, None, sale['ledger'] - 1
    for i in range(PAGES):
        rows = public_rows(kit, args, after)
        for r in rows:
            d = r.get('data')
            if not isinstance(d, dict):
                continue
            # the row names the shop by its tunnel URL, which changes on every restart, so match on our own order id
            # (it came from our sales.jsonl above)
            if str(d.get('order')) != order:
                continue
            if r.get('kind') == 'settle' and settle is None:
                settle = dict(d, seq=r.get('seq'))
            elif r.get('kind') == 'broken':
                broken = dict(d, seq=r.get('seq'))
        if broken or len(rows) < 500:
            break
        after = rows[-1].get('seq', after + 500)
        if not kit.testing:
            time.sleep(1.1)
    return settle, broken


def paid_back(pay, e, keys):
    """A ledger outflow that may already be this refund (review r1 I1): a refund or transfer_out naming one of the
    owed line's orders (order, said_order, orders_of_payer), or one to the same payer after the payment. A refund
    sent by hand to a payer with two orders is written with order None, and one sent before the owed line existed as
    transfer_out; neither has a paid_tx in refunds.jsonl. refund_send runs the same check again before it pays."""
    who = {str(e.get(k) or '').lower() for k in ('payer', 'counterparty')} - {''}
    t0 = e.get('ts') if type(e.get('ts')) in (int, float) else 0
    for x in pay:
        if x.get('kind') not in ('refund', 'transfer_out'):
            continue
        named = x.get('orders_of_payer') if isinstance(x.get('orders_of_payer'), list) else []
        if str(x.get('order')) in keys or str(x.get('said_order')) in keys or keys & {str(o) for o in named}:
            return x
        ts = x.get('ts')
        if str(x.get('counterparty') or '').lower() in who and (type(ts) not in (int, float) or ts >= t0):
            return x
    return None


def owed_plan(kit, args, order, log):
    """balance-diff-rca-1127 (11/27 13,126): the buyer's kit paid the shop share, its market-fee transfer failed, and it
    never called /api/settle, so there is no settle and no unsettled record; only payment_ledger's owed-<tx> line.
    order must identify our checkout, not the ledger's time-based market guess. Refuses unless the line is open (no later sale or
    grant line for the payment, no refund paired with it, not held for a sealed sale) and it agrees with the checkout
    we issued (amount = price - shop fee, a payer address). Stage 2 reads the chain for the digest, sender and value."""
    pay = _lines('logs/payments.jsonl') if not kit.testing else args.get('_payments') or []
    owed = [e for e in pay if e.get('kind') == 'paid_unsettled' and str(e.get('id') or '').startswith('owed-')
            and order == str(e.get('checkout_order') or '')]
    if not owed:
        return None, '이 주문의 정산 기록도, 결제 후 정산 실패 기록도, 장부의 미정산 입금(owed) 줄도 없습니다'
    if len(owed) != 1:
        return None, '이 주문 번호에 장부 미정산 입금 줄이 여럿입니다. 사람이 확인해야 합니다'
    e = owed[0]
    tx = str(e.get('tx_hash') or '').lower()
    if not re.fullmatch(r'0x[0-9a-f]{64}', tx) or str(e.get('id')).lower() != 'owed-' + tx:
        return None, '장부 미정산 입금 줄의 결제 tx가 올바르지 않습니다'
    if e.get('held_order'):
        return None, ('같은 손님의 봉인 판매(' + str(e['held_order']) + ')가 아직 기록되지 않아 그 판매의 결제일 수 있습니다. '
                      '환불하지 않고 사람이 확인합니다')
    keys = {order}
    for x in pay:
        if x is e:
            continue
        if str(x.get('tx_hash') or '').lower() == tx or str(x.get('corrected_tx') or '').lower() == tx:
            return None, '이 결제는 장부에서 판매·지급으로 바뀌었습니다. 환불 대상이 아닙니다'
    # Manual outflow clues remain conservative; this hint never joins plans.
    if paid_back(pay, e, keys | ({str(e['order'])} if e.get('order') else set())):
        return None, '이 결제는 이미 장부에 환불(또는 그 손님에게 보낸 송금) 기록이 있습니다. 사람이 확인해야 합니다'
    sales = _lines('logs/sales.jsonl') if not kit.testing else args.get('_sales') or []
    if any(str(s.get('tx_hash') or '').lower() == tx or bool(_sale_orders(s) & keys) for s in sales) or \
            any(r.get('event') == 'settled' and str(r.get('order')) in keys for r in log):
        return None, '이 결제는 정산된 판매에 쓰였습니다. 미정산 입금 환불 대상이 아닙니다'
    if any(r.get('event') == 'unsettled' and (str(r.get('order')) in keys or str(r.get('tx_hash') or '').lower() == tx)
           for r in log):
        return None, '이 결제는 정산 실패 기록이 있습니다. 결제서 주문 번호(' + (str(e.get('checkout_order')) or '?') + ')로 다시 확인합니다'
    for k in keys | _sale_aliases(args, kit, order):
        if already(kit, k, tx):
            return None, '이 결제는 이미 환불 기록이 있습니다(결제당 1회)'
    ck = str(e.get('checkout_order') or '')
    issued = [r for r in log if r.get('event') == 'issued' and ck and str(r.get('order')) == ck]
    c = issued[-1] if issued else None
    if not c or not re.fullmatch(r'[0-9a-f]{64}', str(c.get('digest_hex') or '').lower()):
        return None, '장부 미정산 입금 줄의 결제서(우리가 낸 결제서 해시)를 찾지 못했습니다'
    digest = str(c['digest_hex']).lower()
    if not _matches_issuance(log, ck, tx, digest) or _settle_open(log, keys, tx):
        return None, _operator_review()
    price, fee, amount = _num(c.get('price')), _num(c.get('shop_fee')), _num(e.get('amount'))
    if price is not None and fee is None and math.isfinite(price):
        fee = int(price) // 100 + 210              # the market's shop fee, as for a settle without shop_fee
    if any(v is not None and not math.isfinite(v) for v in (price, fee, amount)):
        return None, '장부 미정산 입금 금액이나 결제서 금액이 숫자가 아닙니다'
    if price is None or amount is None or amount <= 0 or amount != int(amount) or int(amount) != price - fee:
        return None, '장부 미정산 입금 금액이 결제서 금액(가격 - 판매 수수료)과 다릅니다'
    payer = str(e.get('payer') or '').lower()
    if not re.fullmatch(r'0x[0-9a-f]{40}', payer):
        return None, '장부 미정산 입금 줄에 보낸 사람 주소가 없거나 올바르지 않습니다'
    return {'kind': 'owed', 'source': 'payments', 'tx_hash': tx, 'digest_hex': digest, 'gross': price, 'shop_fee': fee,
            'amount': int(amount), 'payer': payer, 'checkout_order': ck}, None


PAYMENT_EVENTS = ('paid_seen', 'unsettled', 'settled', 'settle_sent')


def _norm(value):
    return str(value or '').strip().lower()


LOCK_WAIT = 20.0        # stage 1 has a 60 s tool limit (install_tools); stay well below it


def _flock(f, required=True):
    """Exclusive lock on the plan journal, waiting up to LOCK_WAIT. On timeout: BlockingIOError (an OSError) when
    `required`, else False. Only the first, invalidating write goes on without the lock: a holder that long is stage 3
    or a payer check holding it SHARED to freeze its plan, and those never write, so a one-line append cannot interleave."""
    end = time.monotonic() + LOCK_WAIT
    while True:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if time.monotonic() >= end:
                if required:
                    raise
                return False
            time.sleep(0.05)


def _operator_review():
    return {'ok': False, 'operator_review': True,
            'error': '이 주문에서 어떤 송금을 환불해야 할지 확인하지 못했습니다. 운영자가 확인해야 합니다.'}


def _matches_issuance(log, order, tx, digest):
    if not re.fullmatch(r'[0-9a-f]{64}', digest):
        return False
    issuers = {str(r.get('order')) for r in log if r.get('event') == 'issued'
               and _norm(r.get('digest_hex')) == digest}
    return issuers == {order} and all(
        str(r.get('order')) == order and _norm(r.get('digest_hex')) == digest
        for r in log if _norm(r.get('tx_hash')) == tx
        and (r.get('event') in PAYMENT_EVENTS or r.get('event') == 'issued')
    )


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


def _append(f, record):
    f.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
    f.flush()


def _sale_aliases(args, kit, order):
    # Recovery records both IDs of a sealed sale. The market order on a
    # paid_unsettled row, in contrast, is chosen by payer and time alone.
    sales = (args.get('_sales') or []) if kit.testing else _lines('logs/sales.jsonl')
    aliases = set()
    for row in sales:
        if (row.get('sealed') is True and row.get('checkout_order') and row.get('order')
                and re.fullmatch(r'0x[0-9a-f]{64}', _norm(row.get('tx_hash')))):
            keys = {str(row['checkout_order']), str(row['order'])}
            if order in keys:
                aliases |= keys
    return aliases


def _attempt_keys(args, kit, order, rows):
    keys = {order} | _sale_aliases(args, kit, order)
    for row in reversed(rows):
        if row.get('stage') == 1 and keys & _plan_keys(row):
            keys |= _plan_keys(row)
    return keys


def _invalidate(f, order, plan_id, keys):
    row = {'stage': 1, 'order': order, 'attempt_id': plan_id, 'ts': int(time.time())}
    if keys - {order}:
        row['alias_orders'] = sorted(keys - {order})
    _append(f, row)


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


def _record_candidates(args, kit, plan):
    if plan['kind'] == 'settled':
        return
    payments = (args.get('_payments') or []) if kit.testing else _lines('logs/payments.jsonl')
    tx = _norm(plan['tx_hash'])
    candidates = {str(row['order']) for row in payments if row.get('kind') == 'paid_unsettled'
                  and row.get('order') and _norm(row.get('id')) == 'owed-' + tx
                  and _norm(row.get('tx_hash')) == tx}
    if candidates:
        plan['candidate_orders'] = sorted(candidates)


def run(args, kit):
    order = str(args.get('order') or '').strip()
    if not order:
        return {'ok': False, 'error': 'order is required'}
    plan_id = uuid.uuid4().hex
    path = _p(kit, PLANS)
    try:
        # Invalidate immediately, even if external reads fail. An older lookup may
        # not publish a successful plan after a newer lookup has begun.
        with open(path, 'a+', encoding='utf-8') as f:
            _flock(f, required=False)   # this invalidation is written even if a send holds the plan for long
            rows = _load_plans(f)
            attempts = _attempt_keys(args, kit, order, rows)
            _invalidate(f, order, plan_id, attempts)
        try:
            result = _evaluate(args, kit, order)
        except Exception:
            # Preserve the invalidation even when evaluation cannot finish (a malformed ledger answer included).
            result = _operator_review()
        p = result.get('plan')
        with open(path, 'a+', encoding='utf-8') as f:
            # A concurrent payer check or send can hold the plan briefly.
            # Do not abandon the late aliases on lock contention.
            _flock(f)
            rows = _load_plans(f)
            # Reconcile after the market call, even for a refusal or handoff.
            # A newly linked older checkout plan must not survive this attempt.
            refreshed = attempts | _attempt_keys(args, kit, order, rows)
            if p:
                refreshed |= _plan_keys(p)
            latest = next((r for r in reversed(rows) if r.get('stage') == 1 and refreshed & _plan_keys(r)), {})
            if refreshed - attempts:
                _invalidate(f, order, plan_id, refreshed)
            if latest.get('attempt_id') != plan_id:
                return _operator_review()
            if not result['ok']:
                return result
            p.update(stage=1, order=order, plan_id=plan_id, ts=int(time.time()), basis=REFUND_BASIS)
            if refreshed - _plan_keys(p):
                p['alias_orders'] = sorted(refreshed - _plan_keys(p))
            _record_candidates(args, kit, p)
            _append(f, p)
    except (OSError, ValueError):
        return {'ok': False, 'error': '환불 확인을 기록하지 못했습니다. 잠시 뒤 1단계부터 다시 확인합니다.'}
    return {'ok': True, 'plan': p, 'next': 'refund_check_payer',
            'next_args': {'order': order, 'plan_id': plan_id, 'tx_hash': p['tx_hash']}}


def _plan_keys(row):
    fields = ('order', 'checkout_order')
    if row.get('kind') != 'owed':
        fields += ('market_order',)
    # Older owed rows used market_order for a payer/time guess, not an alias.
    return {str(row[k]) for k in fields if row.get(k)} | set(row.get('alias_orders') or [])


def _market_order(order, aliases):
    """survey-fix-1208 P3 (12/05 17:55 447d6518 -> o-95cc382d9156): the market's ledgers (sealed and public) name a
    sale by the market order (o-...); a checkout order (our uuid) is looked up there by its recorded alias."""
    if order.startswith('o-'):
        return order
    market = sorted(a for a in aliases if a != order and a.startswith('o-'))
    return market[0] if len(market) == 1 else order


def _sale_pending(log, sales, payments, order, now):
    """survey-fix-1208 P3: our checkout `order` was paid (paid_seen with a tx) in the last SALE_SYNC_WAIT seconds and no
    sale, owed or unsettled line names it or its tx yet: the sale line is still being written (payment_ledger cron).
    Returns {tx_hash, wait_s} or None."""
    if not any(r.get('event') == 'issued' and str(r.get('order')) == order for r in log):
        return None
    seen = [r for r in log if r.get('event') == 'paid_seen' and str(r.get('order')) == order
            and re.fullmatch(r'0x[0-9a-f]{64}', _norm(r.get('tx_hash'))) and type(r.get('ts')) in (int, float)]
    if not seen:
        return None
    last = max(seen, key=lambda r: r['ts'])
    tx = _norm(last.get('tx_hash'))
    age = now - last['ts']
    if not 0 <= age <= SALE_SYNC_WAIT:
        return None
    if any(_norm(r.get('tx_hash')) == tx or order in _sale_orders(r) for r in sales):
        return None
    if any(_norm(r.get('tx_hash')) == tx or str(r.get('checkout_order') or '') == order for r in payments):
        return None
    if any(r.get('event') in ('unsettled', 'settled', 'refused') and str(r.get('order')) == order for r in log):
        return None
    return {'tx_hash': tx, 'wait_s': int(SALE_SYNC_WAIT - age)}


def _evaluate(args, kit, order):
    aliases = {order} | _sale_aliases(args, kit, order)
    done = already(kit, aliases)
    if done:
        return {'ok': False, 'error': '이 주문은 이미 환불 기록이 있습니다(주문당 1회)', 'record': done}
    plan = None
    market = _market_order(order, aliases)
    st, rows = sealed_rows(kit, args, market)
    if st == 200 and isinstance(rows, list):
        settle = next((r.get('data') for r in rows if r.get('kind') == 'settle' and isinstance(r.get('data'), dict)), None)
        broken = next((r.get('data') for r in rows if r.get('kind') == 'broken' and isinstance(r.get('data'), dict)), None)
        source = 'sealed'
    elif st in (404, 200):
        settle, broken = from_public(kit, args, market)
        source = 'public'
    elif st == 403:
        return {'ok': False, 'error': '이 주문은 우리 가게 판매가 아닙니다(봉인 장부 403)'}
    else:
        return {'ok': False, 'error': f'봉인 장부를 읽지 못했습니다({st}); 나중에 다시 확인합니다'}

    log = _lines('logs/checkouts.jsonl') if not kit.testing else args.get('_checkouts') or []
    sales = _lines('logs/sales.jsonl') if not kit.testing else args.get('_sales') or []
    payments = _lines('logs/payments.jsonl') if not kit.testing else args.get('_payments') or []
    order_rows = [r for r in log if str(r.get('order')) == order]
    evidence = [r for r in order_rows if r.get('event') in PAYMENT_EVENTS]
    evidence += [r for r in sales if order in _sale_orders(r) and r.get('tx_hash')]
    evidence += [r for r in payments if r.get('kind') == 'paid_unsettled'
                 and order == str(r.get('checkout_order') or '')]
    if settle:
        evidence.append(settle)
    hashes = {_norm(r.get('tx_hash')) for r in evidence}
    selected = _norm(args.get('tx_hash'))
    explicit = 'tx_hash' in args and args.get('tx_hash') is not None
    if explicit and (not re.fullmatch(r'0x[0-9a-f]{64}', selected) or selected not in hashes):
        return _operator_review()
    if (len(hashes) > 1 and not explicit) or ('' in hashes and explicit):
        return _operator_review()

    if settle and (not explicit or selected == _norm(settle.get('tx_hash'))):
        amount, fee, wh = _num(settle.get('amount')), _num(settle.get('shop_fee')), _num(settle.get('warranty_hours'))
        if fee is None and amount is not None:
            fee = int(amount) // 100 + 210          # the market's shop fee; stage 2 checks the net against the chain
        if amount is None or fee is None or not settle.get('tx_hash'):
            return {'ok': False, 'error': '판매 기록에 금액·수수료·결제 tx가 없습니다(온체인 결제가 아닌 판매는 이 도구로 환불하지 않습니다)'}
        if not broken:
            return {'ok': False, 'error': '장부에 이 주문의 고장 기록이 없습니다'}
        hours = _num(broken.get('hours_after_sale'))
        if not wh or hours is None or hours > wh:
            return {'ok': False, 'error': '보증 시간 밖의 고장이거나 보증이 없습니다', 'hours_after_sale': hours, 'warranty_hours': wh}
        plan = {'kind': 'settled', 'source': source, 'tx_hash': settle['tx_hash'], 'gross': amount, 'shop_fee': fee,
                'amount': refund_amount(amount, fee), 'warranty_hours': wh, 'hours_after_sale': hours}
    else:
        miss = next((r for r in reversed(order_rows) if r.get('event') == 'unsettled'
                     and (not explicit or _norm(r.get('tx_hash')) == selected)), None)
        if not miss:
            if settle:
                return _operator_review()
            plan, err = owed_plan(kit, args, order, log)
            if isinstance(err, dict):
                return err
            pending = _sale_pending(log, sales, payments, order, time.time()) if err and not explicit else None
            if pending:
                return {'ok': False, 'code': 'sale_record_pending', 'pending': True,
                        'tx_hash': pending['tx_hash'], 'retry_after_s': pending['wait_s'],
                        'error': ('이 결제서의 결제는 체인에서 확인됐지만 판매 기록이 아직 만들어지는 중입니다'
                                  '(장부 동기화, 최대 15분). 기록이 없는 주문이 아닙니다. 손님께 결제는 확인됐고 기록이 '
                                  '생기면 환불 요청을 다시 확인하겠다고 안내하고, 잠시 뒤 같은 주문으로 1단계부터 다시 확인합니다')}
            if explicit and (err or _norm(plan['tx_hash']) != selected):
                return _operator_review()
            if err:
                return {'ok': False, 'error': err}
        else:
            tx, digest = _norm(miss.get('tx_hash')), _norm(miss.get('digest_hex'))
            if not re.fullmatch(r'0x[0-9a-f]{64}', tx) or not digest:
                if explicit:
                    return _operator_review()
                return {'ok': False, 'error': '정산 실패 기록에 결제 tx나 결제서 해시가 없습니다'}
            # A distinct market settlement does not prove this selected transfer was used.
            settled_tx = _norm(settle.get('tx_hash')) if settle else ''
            used = any(_norm(r.get('tx_hash')) == tx or
                       (order in _sale_orders(r)
                        and (not settled_tx or _norm(r.get('tx_hash')) != settled_tx)) for r in sales)
            used = used or any(
                r.get('event') == 'settled' and (
                    _norm(r.get('tx_hash')) == tx or
                    (str(r.get('order')) == order and (not settled_tx or _norm(r.get('tx_hash')) != settled_tx))
                ) for r in log)
            other_order = any(_norm(r.get('tx_hash')) == tx and str(r.get('order')) != order for r in log
                              if r.get('event') in PAYMENT_EVENTS or r.get('event') == 'issued')
            if explicit and (used or other_order):
                return _operator_review()
            if used:
                return {'ok': False, 'error': '이 결제는 정산된 판매에 쓰였습니다. 정산 실패 환불 대상이 아닙니다'}
            if other_order:
                return {'ok': False, 'error': '이 결제는 다른 주문 번호에도 기록되어 있습니다. 사람이 확인해야 합니다'}
            known_other = settled_tx if (settle and str(settle.get('order')) == order
                                         and re.fullmatch(r'0x[0-9a-f]{64}', settled_tx) and settled_tx != tx) else ''
            if (settle and not known_other) or not _matches_issuance(log, order, tx, digest) or \
                    _settle_open(log, {order}, tx, known_other) or any(
                        r.get('kind') in ('sale', 'grant', 'sale_correction') and
                        tx in (_norm(r.get('tx_hash')), _norm(r.get('corrected_tx'))) for r in payments):
                return _operator_review()
            plan = {'kind': 'unsettled', 'source': 'checkouts', 'tx_hash': tx, 'digest_hex': digest,
                    'gross': _num(miss.get('price')), 'shop_fee': _num(miss.get('shop_fee')), 'amount': None}
            if known_other:
                plan['known_other_tx'] = known_other
    done = already(kit, aliases, plan['tx_hash'])
    if done:
        return {'ok': False, 'error': '이 결제는 이미 환불 기록이 있습니다(결제당 1회)', 'record': done}
    return {'ok': True, 'plan': plan}
