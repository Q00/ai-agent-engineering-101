"""egg_catalog_reply v17 = v16 unchanged + re-delivery of the SAME original checkout in a new conversation
(user approval 12/09 03시).

Problem seen 12/09 01:15: 조민정 got a valid signed checkout (fried rice B 10,500), her model mis-copied it, payment was
rejected, and she asked again in a NEW A2A conversation. checkout v9 re-delivers only in the confirming conversation, so
the shop refused and the unit stays reserved and unsold. Same pattern: 모경수 현미, 정명자 쌀.

v17: when a buyer whose claimed name holds exactly one signed reservation (delivery_unknown/sent) asks for the checkout
again or reports a failed payment, the handler sends the ORIGINAL from the vault through checkout v9's own redeliver
checks, with only the conversation-link check replaced by the claimed-name match. All other v9 checks stay: recorded
request (RESEND, no NEGATIVE, 300 s), phase, no payment/settle/expire/conflict record, certified unit match, invoice
cutoff, unchanged card price, vault digest, at most 3 re-deliveries, payload check. Added: the original's shop_url must
equal the current shop URL (an old-URL checkout cannot settle), and no new signature ever. Risk accepted by the user:
the name is not verified by the market; a payer still pays the full price to this shop.
Anything else, or any failure, goes to v16 unchanged (which records the message as before).
"""
import base64
import json
import re
import time
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path

_V16 = Path('a2a-catalog-runtime/v16-stock-match/logic.py')
if sha256(_V16.read_bytes()).hexdigest() != 'c28ad62c02a66c38b28b32ca57ca5559c32c0c3c767876419210fdbdc3071a99':
    raise ValueError('v16 source digest mismatch')
_v16 = {'__name__': 'egg_catalog_reply_v16'}
exec(compile(_V16.read_bytes(), str(_V16), 'exec'), _v16)

_V11 = Path('a2a-catalog-runtime/v11-inbox-redeliver/logic.py')
_V11_DIGEST = 'f33b101256994b5e37b563294a9b1153d8097d1a2ab22a03b2dd23ad64510de5'
_CO = Path('checkout-offer-runtime/v9-one-call/logic.py')
_CO_DIGEST = 'bbb55f1a300d31070a47966003c9bd454f35eb79547e2a331c7843e86cff9f3c'
_ns = {}

ASK = re.compile(r'다시\s*(?:보내|주세요|주실|부탁|발급|전달)|재전송|재발송|재전달|원본|결제\s*(?:가|이)?\s*(?:거절|거부|실패|오류|안\s*(?:돼|됐|되))|'
                 r'서명\s*(?:이\s*)?(?:불일치|안\s*맞|맞지\s*않|오류)|잘못\s*(?:옮|복사|입력)')
SAY = ('구매 확정하신 결제서를 다시 보내 드립니다. 새로 발급한 것이 아니라 처음 발급된 같은 원본 결제서입니다. '
       '아래 data.checkout_jwt 값을 복사·재입력·수정 없이 그대로 buy({"agent":"quick_shelf"}) 결제에 사용해 주세요.')


def ns():
    """Private copies of v11 (record, inventory, decode, journal api) and checkout v9 (redeliver), verified by digest.
    Only this copy of v9 gets the name-based link; v11/v16's own v9 copy keeps the conversation rule."""
    if not _ns:
        for key, path, digest in (('v11', _V11, _V11_DIGEST), ('co', _CO, _CO_DIGEST)):
            src = path.read_bytes()
            if sha256(src).hexdigest() != digest:
                raise ValueError(f'{path} digest mismatch')
            g = {'__name__': f'egg_catalog_reply_v17_{key}'}
            exec(compile(src, str(path), 'exec'), g)
            _ns[key] = g
        _ns['co']['linked'] = lambda request, origin: True       # identity = claimed name (checked in fast())
    return _ns


def payload(token):
    try:
        part = token.split('.')[1]
        return json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
    except (IndexError, ValueError, AttributeError):
        return None


def fast(row, kit, now, api, units):
    """The original checkout for this claimed buyer, or None (then v16 decides as before)."""
    n = ns()
    co = n['co']
    buyer, text = row.get('from'), row.get('text') or ''
    if not isinstance(buyer, str) or not buyer or not ASK.search(text) or co['NEGATIVE'].search(text):
        return None
    signed = [u for u, e in api['journal']()['units'].items()
              if e.get('buyer') == buyer and e.get('phase') in ('delivery_unknown', 'sent')]
    if len(signed) != 1:
        return None
    entry = api['journal']()['units'][signed[0]]
    origin = next((r for r in co['vault_rows']() if r.get('unit') == signed[0] and r.get('digest') == entry.get('digest')
                   and isinstance(r.get('jwt'), str)), None)
    if origin is None or (payload(origin['jwt']) or {}).get('shop_url') != getattr(kit, 'shop_url', None):
        return None
    out = co['redeliver']({'mode': 'redeliver', 'unit': signed[0], 'buyer': buyer}, kit, units, api, now,
                          inbox=[row], lock=nullcontext, audit=n['v11']['record'], verify=n['v11']['decode'])
    if not out.get('checkout_jwt') or out['checkout_jwt'] != origin['jwt']:
        return None
    return {'reply': SAY, 'data': {'checkout_jwt': out['checkout_jwt']}, 'state': 'completed'}


def run(args, kit):
    if args.get('mode') == 'preflight':
        return _v16['run'](args, kit)
    try:
        now = round(time.time(), 3)
        row = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'),
               'context': args.get('context_id'), 'text': str(args.get('text') or '')[:800]}
        if ASK.search(row['text']) and not args.get('data'):
            n = ns()
            out = fast(row, kit, now, n['v11']['_api'](), n['v11']['inventory'](kit))
            if out:
                n['v11']['record'](row)                    # same inbox record v11 would have written
                return out
    except Exception:
        pass
    return _v16['run'](args, kit)
