"""Inactive Windows candidate based on sales_handler v38; not a registered tool.

Future activation needs separate approval and a tool permission for writing
reserved_units.lock. Reconcile legacy holds before considering activation.
"""

import json
import msvcrt
import os
import re
import time
import urllib.parse
import urllib.request
from uuid import uuid4


KEYS = {'청소기': 'G59e3e5ff', '계란': 'Gab7c8b3d', '김치': 'G02f9f99c',
        '취나물': 'G159be1f8', '두부': 'Gd0204ca5', '두유': 'G53c53244',
        '갈비탕': 'G0033fd0a', '요거트': 'G5e1cf31d', '쌀': 'G3c4127d8',
        '현미': 'G2b27288a', '귀리': 'G006670f7', '커피': 'G00c60e91',
        '둥굴레차': 'G0746760c', '카라멜': 'G00a44d3b', '쌈채소': 'G1f5bc355'}
PURCHASE = re.compile(
    rf"({'|'.join(KEYS)})(?:\s+(보증 미포함|98,?000원))?\s+"
    r"(?:구매할게요|구매하겠습니다|구매해 주세요|결제서 발급해 주세요)[.!]?"
)
PAUSE = ('결제 오류를 확인 중이라 결제서 발급과 재전송을 일시 중단했습니다. '
         '추가 결제하지 마세요. 기존 결제 건은 거래 기록 확인이 필요합니다.')
REVIEW = '기존 결제 또는 주문 기록 확인 전에는 결제서를 발급하지 않습니다. 추가 결제하지 마세요.'
PAYMENT_FIELDS = {'checkout', 'checkout_jwt', 'receipt', 'mandate_receipt',
                  'payment_mandate', 'checkout_mandate', 'tx_hash', 'fee_tx_hash',
                  'refund', 'refund_request', 'order', 'order_id'}
SUPPORT_TEXT = re.compile(
    r'환불|실패|오류|중복|취소|재발급|재전송|다시\s*보내|이미\s*(?:결제|송금)|'
    r'\b(?:refund|failed|duplicate|cancel|resend|already paid)\b', re.IGNORECASE
)


def reply(text):
    return {'reply': text, 'state': 'input_required'}


def run(args, kit):
    """Keep the entry point paused even if this draft is accidentally called."""
    return reply(PAUSE)


def has_payment_fields(value):
    pending = [value]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if PAYMENT_FIELDS.intersection(value):
                return True
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return False


def inventory(kit, sku):
    req = urllib.request.Request(
        kit.market + '/api/inventory?' + urllib.parse.urlencode({'sku': sku}),
        headers={'authorization': 'Bearer ' + kit.token('shop')},
    )
    with urllib.request.urlopen(req, timeout=8) as response:
        units = json.load(response)
    if isinstance(units, dict):
        return units.get('units') or units.get('items') or []
    return units


def issue_checkout(args, kit):
    """Draft only. A future, separately authorized entry point would call this."""
    task = args.get('task_id')
    text = str(args.get('text') or '')
    data = args.get('data')
    history = args.get('history') or []
    if (not isinstance(task, str) or not task.strip()
            or SUPPORT_TEXT.search(text) or has_payment_fields([data, history])
            or any(SUPPORT_TEXT.search(str(turn.get('them', ''))) for turn in history
                   if isinstance(turn, dict))):
        return reply(REVIEW)
    purchase = PURCHASE.fullmatch(text.strip())
    if not purchase or (data is not None and not isinstance(data, dict)):
        return reply('새 구매 요청인지 확인할 수 없어 결제서를 발급하지 않았습니다.')
    sku, option = KEYS[purchase[1]], purchase[2]
    if (data or {}).get('sku', sku) != sku or (option and sku != KEYS['청소기']):
        return reply(REVIEW)
    customer = str(args.get('claimed_from') or '').strip().casefold()
    try:
        # Each forge invocation starts a new process: a threading lock is not enough.
        with open('reserved_units.lock', 'a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            return issue_under_lock(kit, task, customer, sku, option)
    except Exception:
        return reply('주문 기록 또는 재고를 확인하지 못해 결제서를 보내지 않았습니다. 추가 결제하지 마세요.')


def issue_under_lock(kit, task, customer, sku, option):
    with open('reserved_units.json', encoding='utf-8') as f:
        book = json.load(f)
    held = set()
    for key, record in book.items():
        if record.get('task_id') == task:
            return reply(REVIEW)
        if record.get('status') not in ('pending', 'pending_settlement'):
            continue
        held.add(str(record.get('unit') or key))
        previous_customer = str(record.get('customer') or record.get('buyer') or '').strip().casefold()
        if record.get('sku') == sku and (
            has_payment_fields(record.get('data')) or not customer
            or not previous_customer or previous_customer == customer
        ):
            # Expiry is not proof that a legacy checkout was never paid.
            return reply(REVIEW)
    shop, shop_url = kit.name, kit.shop_url
    if not isinstance(shop, str) or not shop.strip() or not isinstance(shop_url, str):
        return reply(REVIEW)
    parsed = urllib.parse.urlsplit(shop_url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        return reply(REVIEW)
    for unit in inventory(kit, sku):
        uid = str(unit.get('unit') or unit.get('id') or unit.get('unit_id') or '')
        if (uid and uid not in held and uid not in book and unit.get('sku') == sku
                and not (unit.get('expired') or unit.get('is_expired'))):
            break
    else:
        return reply('현재 결제서를 발급할 수 있는 재고가 없습니다.')
    if sku == KEYS['청소기']:
        price = 98000 if option else 120000
    else:
        with open('policy.json', encoding='utf-8') as f:
            margin = float(json.load(f).get('target_margin_pct', 0) or 0) / 100
        cost = int(unit.get('cost', 0) or 0)
        price = max(cost + 210, int((cost + 210) / max(.01, 1 - margin - .01)))
    now = int(time.time())
    payload = {'id': uuid4().hex, 'shop': shop, 'shop_url': shop_url, 'item': sku,
               'unit': uid, 'price': price, 'task': task, 'currency': 'credits',
               'iat': now, 'until': now + 120}
    grade = unit.get('grade') or unit.get('claim')
    if grade in ('A', 'B', 'C'):
        payload['claim'] = grade
    if unit.get('cert') is not None:
        payload['cert'] = unit['cert']
    # Persist the hold before signing; even an uncertain signer failure must not
    # trigger a second issuance. Do not store (or ever return) a cached JWT.
    book[uid] = {'sku': sku, 'unit': uid, 'status': 'pending', 'until': now + 120,
                 'customer': customer, 'task_id': task, 'price': price}
    with open('reserved_units.json.tmp', 'w', encoding='utf-8') as f:
        json.dump(book, f, ensure_ascii=False, separators=(',', ':'))
        f.flush()
        os.fsync(f.fileno())
    os.replace('reserved_units.json.tmp', 'reserved_units.json')
    jwt = kit.sign_jwt(payload, 'shop')
    if not isinstance(jwt, str) or not jwt:
        return reply(REVIEW)
    return dict(reply(f'재고 1개, 총 {price:,}원 결제서를 발급했습니다.'), data={'checkout_jwt': jwt})
