"""Owned G02 customer-discount quote transport (user message 1575374975706075288: a discount may be given when a
customer objects to C grade / short remaining life). This file never chooses a price. The market model picks an
exact integer; this code only accepts it (inside the independently recomputed window) or rejects it. No clamping,
no default percentage, no below-cost authority, no public price change.

Stdlib only, no network, no subprocess. Writes only QUOTES, and only from the owned customer desk. The forged
issuer execs this file by exact sha256 and calls released() / honor(), which never write.

Window for a NEW quote on task T, unit U (G02, grade C, food, warranty 0, unexpired):
  floor   = price_reader.floor_price(max(all_in_cost, cost_upper_bound), seller_fee) from the closure-pinned bounds
  ceiling = current automatic ask - 1, and never above an earlier quote's ceiling for T (ceilings only fall)
Semantics: a quote is non-authoritative; it reserves nothing and signs nothing. It is honoured by the issuer only
while unexpired, for the same task/unit/grade/cert, when the price is still >= the floor recomputed now and <= the
ask recomputed now (a rising ask never raises it; a falling ask below it voids it -> re-quote). A task that already
has a signed checkout keeps its JWT bytes; quotes never touch it. Release is off unless the parent activation
record is accepted and pins this file, price_reader, the frozen checkout and the installed issuer logic."""
import hashlib
import json
import math
import os
import time

SKU = 'G02f9f99c'
POLICY = 'g02-bounded-customer-discount-v1'
OWNER_MESSAGE = '1575374975706075288'
QUOTES = 'discount_quotes.json'
QUOTES_SCHEMA = 'g02-discount-quotes-v1'
ACTIVATION = 'evaluation/discount-g02-claude/DISCOUNT_ACTIVATION.json'
ACTIVATION_SCHEMA = 'g02-discount-activation-v1'
READER = 'price_reader.py'
READER_SHA256 = '80e10f388b6aabf673e162541ba27d478f50195a8965267bc5592343178ee30f'
FROZEN = 'evaluation/price-and-demand-claude/frozen-checkout-v9.py'
FROZEN_SHA256 = 'f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7'
ISSUER = 'tools/kimchi_customer_checkout/logic.py'
CHECKOUT_STATE = 'kimchi_checkout_state_v1.json'
TTL = 1800          # seconds a quote stays honourable; never past the unit's own expiry
FIELDS = ('schema', 'policy', 'owner_message_id', 'task', 'sku', 'unit', 'grade', 'kind', 'cert_sha256', 'currency',
          'warranty_hours', 'price', 'ask_ceiling', 'floor', 'created_at', 'quote_expires_at', 'unit_expires_at',
          'chosen_by')


def _sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def _int(v):
    return type(v) is int and v > 0


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def cert_sha(cert):
    return hashlib.sha256(json.dumps(cert, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _reader(root):
    b = open(os.path.join(root, READER), 'rb').read()
    if hashlib.sha256(b).hexdigest() != READER_SHA256:
        raise ValueError('reader_sha')
    ns = {'__name__': 'price_reader', '__file__': os.path.abspath(os.path.join(root, READER))}
    exec(compile(b, READER, 'exec'), ns, ns)
    return ns


def released(root):
    """True only for a parent-accepted record pinning every byte the discount path depends on."""
    try:
        with open(os.path.join(root, ACTIVATION), encoding='utf-8') as f:
            a = json.load(f)
        return isinstance(a, dict) and a.get('schema') == ACTIVATION_SCHEMA and a.get('accepted') is True \
            and a.get('generation_only') is not True and a.get('owner_message_id') == OWNER_MESSAGE \
            and a.get('helper_sha256') == _sha(os.path.abspath(__file__)) \
            and a.get('reader_sha256') == READER_SHA256 == _sha(os.path.join(root, READER)) \
            and a.get('frozen_sha256') == FROZEN_SHA256 == _sha(os.path.join(root, FROZEN)) \
            and a.get('issuer_logic_sha256') == _sha(os.path.join(root, ISSUER))
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def window(root, unit, ask, now=None):
    """(floor, ceiling) for a concession on this exact inventory unit, or None. ceiling < ask always."""
    now = time.time() if now is None else now
    try:
        r = _reader(root)
        if r['activation'](root)[0] not in ('active', 'staging'):     # closure pins cover the bounds bytes
            return None
        b = r['_load'](os.path.join(root, r['BOUNDS']))
        s = b['skus'][SKU]
        c = unit.get('cert') if isinstance(unit, dict) else None
        if b.get('below_cost_liquidation') is not False or not _int(ask) \
                or unit.get('sku') != SKU or unit.get('unit') != s['unit'] or unit.get('grade') != 'C' \
                or s.get('kind') != 'food' or s.get('offered_warranty_hours') != 0 \
                or not (_num(unit.get('expires_at')) and unit['expires_at'] > now) \
                or not (isinstance(c, dict) and isinstance(c.get('cert'), dict) and c['cert'].get('unit') == unit['unit']
                        and c['cert'].get('sku') == SKU and isinstance(c.get('sig'), str) and c['sig']):
            return None
        floor = r['floor_price'](max(s['all_in_cost_credits'], s.get('cost_upper_bound_credits', 0)), b['seller_fee'])
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    return (floor, ask - 1) if _int(floor) and floor <= ask - 1 else None


def _store(root):
    p = os.path.join(root, QUOTES)
    if not os.path.exists(p):
        return {'schema': QUOTES_SCHEMA, 'quotes': {}}
    with open(p, encoding='utf-8') as f:
        st = json.load(f)
    if not isinstance(st, dict) or st.get('schema') != QUOTES_SCHEMA or not isinstance(st.get('quotes'), dict):
        raise ValueError('quotes_corrupt')
    return st


def load(root, task):
    try:
        q = _store(root)['quotes'].get(task)
    except (OSError, ValueError):
        return None
    return q if isinstance(q, dict) and set(q) == set(FIELDS) else None


def _signed(root, task):
    try:
        with open(os.path.join(root, CHECKOUT_STATE), encoding='utf-8') as f:
            old = json.load(f).get('reservations', {}).get(task)
        return isinstance(old, dict) and bool(old.get('jwt'))
    except FileNotFoundError:
        return False
    except (OSError, ValueError, AttributeError):
        return True             # unreadable state: treat as signed, so no new quote is ever built on it


def make(root, task, unit, ask, price, now=None):
    """(quote, None) or (None, reason). price is the market model's exact choice; never altered."""
    now = int(time.time() if now is None else now)
    if not (isinstance(task, str) and task):
        return None, 'no_task'
    if not _int(price):
        return None, 'price_not_positive_int'
    if _signed(root, task):
        return None, 'task_already_signed'
    w = window(root, unit, ask, now)
    if w is None:
        return None, 'no_concession_window'
    prior = load(root, task)
    ceiling = min(w[1], prior['ask_ceiling'], prior['price']) if prior else w[1]
    if price < w[0]:
        return None, 'below_floor'
    if price > ceiling:
        return None, 'above_ceiling'
    q = {'schema': QUOTES_SCHEMA, 'policy': POLICY, 'owner_message_id': OWNER_MESSAGE, 'task': task, 'sku': SKU,
         'unit': unit['unit'], 'grade': unit['grade'], 'kind': 'food', 'cert_sha256': cert_sha(unit['cert']),
         'currency': 'credits', 'warranty_hours': 0, 'price': price, 'ask_ceiling': ceiling, 'floor': w[0],
         'created_at': now, 'quote_expires_at': int(min(now + TTL, unit['expires_at'])),
         'unit_expires_at': unit['expires_at'], 'chosen_by': 'market_model'}
    return q, None


def save(root, q):
    """Durable single-writer quote transport; never raise an existing offered price or ceiling."""
    p = os.path.join(root, QUOTES)
    lock = p + '.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError('quotes_busy') from None
    try:
        st = _store(root)
        old = st['quotes'].get(q['task'])
        if isinstance(old, dict) and (q['ask_ceiling'] > old.get('ask_ceiling', 0)
                                     or q['price'] > old.get('price', 0)):
            raise ValueError('ceiling_raise')
        st['quotes'][q['task']] = q
        with open(p + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(p + '.tmp', p)
    finally:
        try:
            try:
                os.unlink(p + '.tmp')
            except FileNotFoundError:
                pass
        finally:
            os.close(fd)
            os.unlink(lock)


def honor(root, task, unit, ask, offered, now=None):
    """Issuer-side check at sign time on the unit the issuer itself selected. Exact quote price or None."""
    now = time.time() if now is None else now
    q = load(root, task)
    try:
        if q is None or not _int(offered) or offered != q['price'] or q['policy'] != POLICY \
                or q['owner_message_id'] != OWNER_MESSAGE or q['chosen_by'] != 'market_model' \
                or (q['task'], q['sku'], q['unit'], q['grade'], q['currency'], q['warranty_hours'], q['kind']) != \
                (task, SKU, unit.get('unit'), unit.get('grade'), 'credits', 0, 'food') \
                or q['cert_sha256'] != cert_sha(unit.get('cert')) or not (_num(q['quote_expires_at']) and q['quote_expires_at'] > now):
            return None
        w = window(root, unit, ask, now)
        if w is None or not (w[0] <= q['price'] <= min(w[1], q['ask_ceiling'])):
            return None
    except (KeyError, TypeError, AttributeError):
        return None
    return q['price']
