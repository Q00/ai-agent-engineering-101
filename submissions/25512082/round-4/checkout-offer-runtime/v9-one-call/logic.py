"""checkout_offer v9 = v8 + one-call commit on a recorded buyer confirmation + linked re-delivery of the original.

Why: on 12/07 at 03:46 and 04:13 a sale needed three model turns (mode missing -> hold -> issue). The reply carrying
the checkout came after the 80 s A2A wait, so a signed checkout stayed reserved and never reached the buyer.

1. Commit in one call, only on the buyer's own recorded words. A call without mode, with mode=commit, or with
   mode=hold becomes one commit (hold, issue and sign under one lock) only when the latest message of that buyer,
   recorded by the A2A handler in a2a-inbox.jsonl, confirms this price and asks for the checkout now, after the price
   quote that v8 requires. The model's ready/budget flags never decide. An explicit hold stays a hold unless that
   recorded message confirms an immediate purchase. One recorded confirmation signs at most one checkout.
2. Sign only while the reply can still reach the buyer: no signature when the confirming message arrived more than
   SIGN_BUDGET seconds ago (the A2A wait is 80 s). The tool then reserves nothing and says how to answer.
3. issue without hold_ref uses the caller's own temporary hold and also needs the recorded confirmation.
4. redeliver returns the original checkout, with no new signature, only to a request made in the same A2A
   conversation (task or context id assigned by this shop's server) as the confirmation that produced it, while the
   reservation, certified unit, public price and invoice cutoff are still valid and no payment or settlement exists.
   A display name alone never qualifies. Without a recorded conversation link re-delivery is refused.
5. A signed reservation of the same buyer that was never confirmed delivered is reported as such, so the agent
   cannot tell the buyer it was delivered.
6. Until the handler has started recording (no a2a-inbox.jsonl yet) the tool behaves exactly as v8, so registering
   this tool before the handler does not stop sales.
Checkouts are kept in checkout-vault.jsonl (mode 600), never in notes. Everything else is v8 -> v7, loaded from their
verified sources.
"""
import fcntl
import hashlib
import json
import os
import re
import time
from pathlib import Path

_V8 = Path('checkout-offer-runtime/v8-quote-evidence/logic.py')
if hashlib.sha256(_V8.read_bytes()).hexdigest() != '18d9bdba897b25f624e4f181120e3c81a682632d2f01133a082a00d4520f4033':
    raise ValueError('v8 source digest mismatch')
_v8 = {}
exec(compile(_V8.read_bytes(), str(_V8), 'exec'), _v8)

INBOX = 'a2a-inbox.jsonl'
VAULT = 'checkout-vault.jsonl'
VAULT_LOCK = 'checkout-vault.lock'
CONFIRM_WINDOW = 300          # the confirming message must be at most this old for a commit or a re-delivery request
SIGN_BUDGET = 50              # no new signature later than this after the confirming message arrived (A2A wait 80 s)
MAX_REDELIVERIES = 3

CONFIRM = re.compile(r'구매\s*확정|구매확정|살게요|사겠습니다|살께요|구매(?:하겠습니다|할게요|할께요|합니다)|'
                     r'주문(?:할게요|하겠습니다|합니다)|결제서\s*(?:를\s*|좀\s*)?(?:보내|주세요|부탁|발급|주시면)')
PAY_NOW = re.compile(r'즉시\s*결제|바로\s*결제|지금\s*결제|결제\s*준비|결제(?:할게요|하겠습니다|합니다)|'
                     r'결제서\s*(?:를\s*|좀\s*)?(?:보내|주세요|부탁|발급|주시면)')
NEGATIVE = re.compile(r'안\s*(?:살|사요|삽니다|할게요|하겠|해요)|구매\s*안|안\s*사|취소|보류|나중에\s*(?:살|구매)|'
                      r'생각해\s*볼|고민|필요\s*없|하지\s*마|않겠|않을|안\s*할')
HOLD_ONLY = re.compile(r'잡아\s*(?:두|주|놔)|예약(?:만|해\s*두|해\s*놔)|홀드|\bhold\b|나중에\s*결제|결제는\s*(?:나중|이따|내일)')
RESEND = re.compile(r'다시\s*(?:보내|주세요|부탁|발급)|재전송|재발송|못\s*받|안\s*왔|안\s*받|결제서')
AMOUNT = re.compile(r'(\d{1,3}(?:,\d{3})+|\d+)\s*(?:원|크레딧|credits?)|(\d{1,3}(?:,\d{3})+)')
LATE_SAY = ('결제서 준비가 끝났습니다. 이 대화에서 "결제서 보내 주세요"라고 한 번 더 말씀해 주시면 바로 보내 드립니다.')


def read_rows(path, tail_bytes=300_000):
    p = Path(path)
    if not p.exists():
        return []
    with p.open('rb') as f:
        f.seek(max(0, p.stat().st_size - tail_bytes))
        lines = f.read().decode('utf-8', 'ignore').splitlines()
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def recording():
    return Path(INBOX).exists()


def amounts(text):
    return {int((a or b).replace(',', '')) for a, b in AMOUNT.findall(text)}


def intent(text):
    """confirm: buys now and wants the checkout; hold: wants the item kept only; None otherwise."""
    if not isinstance(text, str) or NEGATIVE.search(text):
        return None
    if HOLD_ONLY.search(text):
        return 'hold'
    if CONFIRM.search(text) and PAY_NOW.search(text):
        return 'confirm'
    return None


def confirmation(buyer, price, quote_ts, now, inbox, used):
    """The buyer's latest recorded message after the quote that confirms this price, or (None, reason)."""
    rows = [r for r in inbox if r.get('from') == buyer and isinstance(r.get('ts'), (int, float))
            and quote_ts < r['ts'] <= now and now - r['ts'] <= CONFIRM_WINDOW]
    if not rows:
        return None, 'no recorded buyer message after the quote'
    last = max(rows, key=lambda r: r['ts'])
    kind = intent(last.get('text'))
    if kind != 'confirm':
        return None, 'hold only' if kind == 'hold' else 'the recorded buyer message does not confirm an immediate purchase'
    named = {a for a in amounts(last['text']) if a >= 1000}
    if named and named != {price}:
        return None, 'the recorded buyer message names another price'
    if (buyer, last['ts']) in used:
        return None, 'this confirmation already produced a checkout'
    return last, None


def vault_rows():
    return read_rows(VAULT, 2_000_000)


def vault_append(row):
    old = os.umask(0o077)                       # created owner-only; open() keeps the tool's write permission check
    try:
        with open(VAULT, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    finally:
        os.umask(old)
    os.chmod(VAULT, 0o600)


def template(args):
    sample = {k: args.get(k, f'<{k}>') for k in ('unit', 'sku', 'grade', 'price', 'buyer')}
    sample.update(mode='commit', request='<확정 메시지 id>', quantity=1, agreed=True, ready=True, budget=args.get('price', '<price>'))
    return sample


def undelivered(args, api):
    """A signed reservation of this unit for this buyer that was never confirmed delivered, as an explicit answer."""
    entry = api['journal']()['units'].get(args.get('unit'))
    if entry and entry.get('buyer') == args.get('buyer') and entry.get('phase') == 'delivery_unknown':
        return {'error': 'this buyer already has a signed checkout for this unit whose delivery is NOT confirmed',
                'delivery': 'not confirmed', 'new_signature': False,
                'say': '결제서 전달이 확인되지 않았습니다. 전달됐다고 말하지 말고, 같은 대화에서 "결제서 보내 주세요"라고 요청해 달라고 안내하세요.'}
    return None


def evidence(args, now, talk, inbox):
    """(confirming buyer message, None) or (None, refusal) from the recorded quote and the recorded buyer words."""
    buyer, price = args.get('buyer'), args.get('price')
    if not isinstance(buyer, str) or type(price) is not int:
        return None, {'error': 'buyer and integer price required', 'example': template(args)}
    quote = _v8['quote_evidence'](buyer, price, now, talk)
    if quote is None:
        return None, {'error': 'no recorded quote: first tell this buyer the product, grade, quantity 1 and this exact '
                               'price in a reply, without a checkout, and wait for the buyer to confirm in a new message',
                      'reservation': 'none'}
    used = {(r.get('buyer'), r.get('confirmation_ts')) for r in vault_rows()}
    row, why = confirmation(buyer, price, quote['ts'], now, read_rows(INBOX) if inbox is None else inbox, used)
    if row is None:
        return None, {'error': f'no checkout: {why}', 'reservation': 'none'}
    if now - row['ts'] > SIGN_BUDGET:
        return None, {'error': f'too late to deliver within this message ({int(now - row["ts"])} s since it arrived): '
                               'nothing reserved or signed', 'reservation': 'none', 'say': LATE_SAY}
    return row, None


def signed(args, out, row, now):
    if isinstance(out, dict) and out.get('checkout_jwt'):
        token = out['checkout_jwt']
        vault_append({'unit': args['unit'], 'buyer': args['buyer'], 'price': args['price'], 'issued_at': now,
                      'digest': '0x' + hashlib.sha256(token.encode()).hexdigest(), 'confirmation_ts': row['ts'],
                      'task': row.get('task'), 'context': row.get('context'), 'jwt': token})
    return out


def guarded(fn):
    """Serialise on the vault lock so one confirmation cannot sign twice, even for two units at once."""
    with open(VAULT_LOCK, 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return fn()


def commit_call(args, kit, units, api, now, clock=None, talk=None, inbox=None):
    def body():
        rows = _v8['talk_rows']() if talk is None else talk
        row, refusal = evidence(args, now, rows, inbox)
        if refusal:
            return undelivered(args, api) or refusal
        call = {k: v for k, v in args.items() if k != 'hold_ref'}
        call.update(mode='commit', agreed=True, ready=True, budget=args['price'], quantity=1,
                    request=args.get('request') if isinstance(args.get('request'), str) and args['request'].strip()
                    else f"inbox:{row['ts']}")
        try:
            out = _v8['locked_call'](call, kit, units, api, now, clock, rows=rows)
        except ValueError:
            gone = undelivered(args, api)
            if gone:
                return gone
            raise
        return signed(args, out, row, now)
    return guarded(body)


def own_hold(args, api):
    entry = api['journal']()['units'].get(args.get('unit'))
    if entry and entry.get('phase') == 'held' and entry.get('buyer') == args.get('buyer'):
        return entry['reference']
    return None


def linked(request, origin):
    """Same A2A conversation: a task or context id assigned by this shop's server matches the confirmation's."""
    return any(origin.get(k) and request.get(k) == origin.get(k) for k in ('task', 'context'))


def redeliver(args, kit, units, api, now, inbox=None, scan=None, lock=None, audit=None, verify=None):
    unit, buyer = args.get('unit'), args.get('buyer')
    if not isinstance(unit, str) or not isinstance(buyer, str):
        return {'error': 'unit and buyer required'}
    asks = [r for r in (read_rows(INBOX) if inbox is None else inbox) if r.get('from') == buyer
            and isinstance(r.get('ts'), (int, float)) and 0 <= now - r['ts'] <= CONFIRM_WINDOW
            and RESEND.search(str(r.get('text', ''))) and not NEGATIVE.search(str(r.get('text', '')))]
    if not asks:
        return {'error': 'no recorded request from this buyer for the checkout'}
    ask = max(asks, key=lambda r: r['ts'])
    with (lock or api['reservation_lock'])():
        state = api['journal']()
        entry = state['units'].get(unit)
        if not entry or entry.get('phase') not in ('delivery_unknown', 'sent') or entry.get('buyer') != buyer:
            return {'error': 'no signed reservation of this unit for this buyer'}
        if unit in state.get('blocked', {}) or (state.get('events') or {}).get(unit) or any(
                k.endswith(':' + unit) for k in state.get('alerts', {}) if k.startswith(('payment:', 'settle:', 'expire:', 'conflict:'))):
            return {'error': 'reservation has a payment, settlement or conflict record; no re-delivery'}
        row = next((u for u in units if u.get('unit') == unit), None)
        if not row or row.get('sku') != entry.get('sku') or row.get('grade') != entry.get('grade'):
            return {'error': 'certified unit no longer matches the reservation'}
        if row.get('expires_at') and now >= row['expires_at'] - 3600:
            return {'error': 'invoice cutoff reached'}
        listing = next((p for p in api['read_json']('card.json')['products'] if p.get('unit') == unit), None)
        if not listing or listing.get('price') != entry.get('price'):
            return {'error': 'public price changed since issuance'}
        vault = vault_rows()
        origin = next((r for r in vault if r.get('unit') == unit and r.get('digest') == entry.get('digest') and r.get('jwt')), None)
        if origin is None:
            return {'error': 'original checkout not in the vault'}
        if not linked(ask, origin):
            return {'error': 'request is not in the conversation that confirmed this checkout; identity not established'}
        if sum(1 for r in vault + read_rows(INBOX) if r.get('redelivered') == unit) >= MAX_REDELIVERIES:
            return {'error': 're-delivery limit reached'}
        token = origin['jwt']
        if '0x' + hashlib.sha256(token.encode()).hexdigest() != entry.get('digest'):
            return {'error': 'original checkout does not match the reservation digest'}
        payload = verify(token) if verify else _v8['_v7']['verified_payload'](token, kit.address('shop'))
        if not payload or payload.get('unit') != unit or payload.get('price') != entry.get('price'):
            return {'error': 'original checkout does not verify against this reservation'}
        (audit or vault_append)({'redelivered': unit, 'buyer': buyer, 'at': now, 'digest': entry.get('digest'),
                                 'task': ask.get('task'), 'context': ask.get('context'), 'status': 'answered, delivery not confirmed'})
        return {'checkout_jwt': token, 'reservation': 'redelivered', 'new_signature': False}


def locked_call(args, kit, units, api, now, clock=None, talk=None, inbox=None, scan=None):
    mode = args.get('mode')
    if inbox is None and not recording():
        if mode == 'redeliver':
            return {'error': 'buyer messages are not recorded yet; re-delivery unavailable'}
        return _v8['locked_call'](args, kit, units, api, now, clock, rows=talk)      # v8 until the handler records
    if mode == 'redeliver':
        return redeliver(args, kit, units, api, now, inbox, scan)
    if mode == 'issue':
        ref = own_hold(args, api)
        if ref is None or args.get('hold_ref', ref) != ref:
            return undelivered(args, api) or {'error': 'issue needs your own temporary hold of this unit for this buyer',
                                              'example': template(args)}

        def body():
            rows = _v8['talk_rows']() if talk is None else talk
            row, refusal = evidence(args, now, rows, inbox)
            if refusal:
                return refusal
            call = dict(args, hold_ref=ref, ready=True, budget=args['price'])
            return signed(args, _v8['locked_call'](call, kit, units, api, now, clock, rows=rows), row, now)
        return guarded(body)
    if mode in (None, 'commit', 'hold'):
        if mode == 'hold':
            rows = read_rows(INBOX) if inbox is None else inbox
            recent = [r for r in rows if r.get('from') == args.get('buyer') and isinstance(r.get('ts'), (int, float))
                      and 0 <= now - r['ts'] <= CONFIRM_WINDOW]
            if not recent or intent(max(recent, key=lambda r: r['ts']).get('text')) != 'confirm':
                return _v8['locked_call'](args, kit, units, api, now, clock, rows=talk)   # a real hold stays a hold
            inbox = rows
        return commit_call(args, kit, units, api, now, clock, talk, inbox)
    return {'error': 'mode is commit (default), hold, issue or redeliver', 'example': template(args)}


def run(args, kit):
    from runpy import run_path
    import httpx
    try:
        api = run_path('tools/reservation_safety/logic.py')
        return locked_call(args, kit, _v8['_v7']['get_inventory'](kit), api, int(time.time()), time.time)
    except (KeyError, ValueError, TypeError, OSError, httpx.HTTPError) as exc:
        return {'error': str(exc)}
