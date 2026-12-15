"""Unpaid checkouts written as lost deals (main 12/01 21:40 #2).

A sealed checkout we issued that nobody paid within UNPAID_AFTER is a deal we lost. One row per order in
logs/lost_deals.jsonl, with the buyer, the item, the price on the checkout and the customer's last words in that
conversation. Not written when the same order or the same buyer and SKU was paid later (a reissue that sold).
The reason never names the out-of-stock words, so food_candidates does not read these rows as a reason to buy.
Called from checkout_watch under its lock; any failure here leaves the delivery watch as it was."""
import json
import re
import time

UNPAID_AFTER = 3600            # a checkout not paid an hour after it was issued is taken as lost
LOOKBACK = 26 * 3600           # only recent checkouts: no backfill of the whole history
REASON = '결제서 미결제 만료'
BY = 'lost_deal_auto'
REISSUE = re.compile(r'-\d{1,2}$')  # a reissue in the same conversation is <task>-2, <task>-3 (review r1 I)


def conversation(order):
    return REISSUE.sub('', str(order or ''))


def _rows(path):
    try:
        with open(path, encoding='utf-8') as f:
            lines = f.read().split('\n')
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def unpaid(issued, sales, now):
    """Issued checkouts older than UNPAID_AFTER (within LOOKBACK) with no payment, newest per order."""
    paid_digest = {r.get('checkout_digest_hex') for r in sales if r.get('checkout_digest_hex')}
    paid_order = {r.get('checkout_order') for r in sales if r.get('checkout_order')}
    paid_conv = {(conversation(r.get('checkout_order')), r.get('sku')) for r in sales if r.get('checkout_order')}
    paid_unit = {r.get('unit') for r in sales if r.get('unit')}
    paid_at = {}                                       # (buyer, sku) -> paid issue times
    for r in issued:
        if r.get('digest_hex') in paid_digest:
            paid_at.setdefault((r.get('buyer'), r.get('sku')), []).append(r.get('ts') or 0)
    last = {}
    for r in issued:
        ts = r.get('ts')
        if not isinstance(ts, (int, float)) or not r.get('order') or not (UNPAID_AFTER <= now - ts < LOOKBACK):
            continue
        if r.get('digest_hex') in paid_digest or r['order'] in paid_order or r.get('unit') in paid_unit:
            continue
        if (conversation(r['order']), r.get('sku')) in paid_conv:   # that conversation bought this item
            continue
        if r.get('buyer') and any(t >= ts for t in paid_at.get((r.get('buyer'), r.get('sku')), [])):
            continue
        k = (conversation(r['order']), r.get('sku'))   # one row per conversation and item, reissues together
        if k not in last or ts > last[k].get('ts', 0):
            last[k] = r
    # an order paid through any of its checkouts is not lost
    paid_orders = {r.get('order') for r in issued if r.get('digest_hex') in paid_digest}
    return [r for r in last.values() if r['order'] not in paid_orders]


def record(d, now=None):
    """Append the new rows; returns how many. d is the round-4 directory (pathlib.Path)."""
    now = time.time() if now is None else now
    logs = d / 'logs'
    issued = [r for r in _rows(logs / 'checkouts.jsonl') if r.get('event') == 'issued']
    lost = unpaid(issued, _rows(logs / 'sales.jsonl'), now)
    if not lost:
        return 0
    path = logs / 'lost_deals.jsonl'
    old = _rows(path)
    done = {(conversation(r.get('order')), r.get('sku')) for r in old if r.get('by') == BY}
    refused = {(r.get('customer'), r.get('sku')): r.get('ts') or 0 for r in old
               if str(r.get('reason') or '').startswith('손님 거절')}
    lost = [r for r in lost if (conversation(r['order']), r.get('sku')) not in done
            and refused.get((r.get('buyer'), r.get('sku')), -1) < (r.get('ts') or 0)]   # its no is already a row
    if not lost:
        return 0
    tasks = ({r['order'] for r in lost} | {r.get('holder') for r in lost if r.get('holder')}
             | {conversation(r['order']) for r in lost})
    said = {}
    for m in _rows(logs / 'messages.jsonl'):
        if m.get('dir') == 'in' and m.get('task') in tasks:
            said[m['task']] = str(m.get('text') or '')[:200]
    out = []
    for r in sorted(lost, key=lambda r: r.get('ts', 0)):
        out.append({'ts': int(now), 'customer': r.get('buyer') or '(익명)', 'item': r.get('sku'), 'sku': r.get('sku'),
                    'offered_price': r.get('price'), 'grade_stock': r.get('grade'), 'wanted': '1개',
                    'last_message': (said.get(r['order']) or said.get(r.get('holder'))
                                     or said.get(conversation(r['order'])) or ''),
                    'reason': REASON, 'by': BY, 'order': r['order'], 'issued_at': r.get('ts')})
    with open(path, 'a', encoding='utf-8') as f:
        for row in out:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return len(out)
