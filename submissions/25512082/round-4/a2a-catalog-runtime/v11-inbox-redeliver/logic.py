"""egg_catalog_reply v11 = v10 + a record of every buyer message + instant, conversation-linked re-delivery.

1. Every A2A message that reaches the shop is appended to a2a-inbox.jsonl (time, claimed buyer, task id, context id,
   text) before anything else. checkout_offer v9 signs a one-call commit only when this record shows the buyer's own
   confirmation, and links re-delivery to the conversation ids recorded here.
2. When a buyer asks for the checkout again in the same A2A conversation (task or context id assigned by this shop's
   server) as the confirmation that produced exactly one signed, undelivered or delivered reservation, the handler
   answers at once with the original through checkout_offer v9's re-delivery checks. No signature: this tool has no
   wallet permission. A display name alone never qualifies.
3. Anything else, and any failure on the way (missing or mismatched checkout v9 source, inventory error), goes to v10
   unchanged, so registering this tool alone, or before checkout_offer v9, keeps today's behaviour plus the record.
"""
import base64
import json
import os
import time
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path

import httpx

_V10 = Path('a2a-catalog-runtime/v10-purchase-language/logic.py')
if sha256(_V10.read_bytes()).hexdigest() != '4d54a66ab6bfcf8dfaf5f3b6c30ae2e3a1d40fde6a769459cb48445c54c91737':
    raise ValueError('v10 source digest mismatch')
_v10 = {}
exec(compile(_V10.read_bytes(), str(_V10), 'exec'), _v10)

INBOX = 'a2a-inbox.jsonl'
_CO = Path('checkout-offer-runtime/v9-one-call/logic.py')
_CO_DIGEST = 'bbb55f1a300d31070a47966003c9bd454f35eb79547e2a331c7843e86cff9f3c'
_co = {}


def co():
    """checkout_offer v9's checks, loaded once from their verified source; raises if absent or altered."""
    if not _co:
        source = _CO.read_bytes()
        if sha256(source).hexdigest() != _CO_DIGEST:
            raise ValueError('checkout v9 source digest mismatch')
        ns = {}
        exec(compile(source, str(_CO), 'exec'), ns)
        _co.update(ns)
    return _co


def record(row):
    old = os.umask(0o077)
    try:
        with open(INBOX, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    finally:
        os.umask(old)


def decode(token):
    """Payload of a checkout whose digest already equals the reservation's (checkout_offer verified it when signing)."""
    try:
        part = token.split('.')[1]
        return json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
    except (IndexError, ValueError):
        return None


def inventory(kit):
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=3)
    r.raise_for_status()
    return r.json()['units']


def _api():
    from runpy import run_path
    return run_path('tools/reservation_safety/logic.py')


def redelivery(args, kit, now, row):
    c = co()
    buyer, text = row['from'], row['text']
    if not isinstance(buyer, str) or not buyer or not (c['RESEND'].search(text) or c['intent'](text) == 'confirm'):
        return None
    if not (row.get('task') or row.get('context')):
        return None
    api = _api()
    signed = [u for u, e in api['journal']()['units'].items()
              if e.get('buyer') == buyer and e.get('phase') in ('delivery_unknown', 'sent')]
    if len(signed) != 1:
        return None
    out = c['redeliver']({'mode': 'redeliver', 'unit': signed[0], 'buyer': buyer}, kit, inventory(kit), api, now,
                         inbox=[row], lock=nullcontext, audit=record, verify=decode)
    if not out.get('checkout_jwt'):
        return None
    return {'reply': '구매 확정하신 결제서를 다시 보내 드립니다. 새로 발급한 것이 아니라 처음 발급된 같은 결제서입니다. '
                     '아래 결제서 원문으로 buy({"agent":"quick_shelf"})를 호출해 결제해 주세요.',
            'data': {'checkout_jwt': out['checkout_jwt']}, 'state': 'completed'}


def run(args, kit):
    if args.get('mode') == 'preflight':
        return _v10['run'](args, kit)
    now = round(time.time(), 3)              # one clock for the record and the re-delivery check
    row = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'),
           'context': args.get('context_id'), 'text': str(args.get('text') or '')[:800]}
    try:
        record(row)
    except Exception:
        pass
    try:
        fast = redelivery(args, kit, now, row)
        if fast:
            return fast
    except Exception:                       # the fast path never blocks the normal v10 answer
        pass
    return _v10['run'](args, kit)
