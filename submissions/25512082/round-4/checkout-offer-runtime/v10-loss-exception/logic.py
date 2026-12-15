"""checkout_offer v10 = v9 + a user-approved loss-sale exception for specific certified units (PROPOSAL, not deployed).

Why: on 12/07 20:31 a buyer confirmed 현미 at 5,490 (a user-approved clearance price) and v7's rule
`route=='normal' and net<profit` refused it ('profit below minimum', net -671). The general profit floor stays.
v10 only lets a loss through when ALL of these hold, and otherwise behaves exactly like v9:
  - the unit is one of LOSS_CANDIDATES (hard-coded here: the three units the user named on 12/07 20:3x),
  - loss-sale-approvals.json is well formed and holds an entry for that unit and sku,
  - the requested price equals the approved price exactly (the card must show that price too: v7/available_listing
    refuses any price that is not the public card price),
  - the real loss (-net) is at most max_loss, and the approval has not expired.
How: the certified inventory row of that one unit is passed to v9 with cost lowered by max_loss, so v7's existing
checks (net >= 0 at the hold and again at issuance) mean real_net >= -max_loss. Nothing else changes: recorded
quote, recorded confirmation, one-call commit, 50 s signing budget, vault, linked re-delivery, duplicate refusal.
The reported net is corrected back to the real value. A malformed approvals file disables every exception
(fail closed: the normal profit rule applies to all units). New purchases keep the normal profit rule.

Re-delivery (12/07 11:22, 유태희): "...결제서 원본을 다시 보내 주세요. 서명 확인 전에는 결제하지 않겠습니다." was refused
because v9's NEGATIVE matched '않겠'. A conditional deferral ("<확인> 전에는/전까지 결제하지 않겠습니다" ending its clause)
is not a cancel. v10 removes only that clause, and only when the message explicitly asks again (다시 보내/재전송/원본...),
before v9's unchanged RESEND / NEGATIVE checks; any real cancel (취소, 구매 안 할게요, 필요 없, 안 살...) anywhere else
in the message still blocks. Every other re-delivery check is v9's (same conversation, vault digest, max 3).
"""
import hashlib
import json
import re
import time
from pathlib import Path

_V9 = Path('checkout-offer-runtime/v9-one-call/logic.py')
if hashlib.sha256(_V9.read_bytes()).hexdigest() != 'bbb55f1a300d31070a47966003c9bd454f35eb79547e2a331c7843e86cff9f3c':
    raise ValueError('v9 source digest mismatch')
_v9 = {}
exec(compile(_V9.read_bytes(), str(_V9), 'exec'), _v9)

APPROVALS = 'loss-sale-approvals.json'
LOSS_CANDIDATES = frozenset({'u-63d02a05e023', 'u-9d491f8f79ba', 'u-66b2ba910464'})
MAX_LOSS_CAP = 1000            # no single approval may allow a larger loss
MAX_VALIDITY = 7 * 86400       # an approval may not be valid for longer than this after it was given
FIELDS = {'unit': str, 'sku': str, 'price': int, 'max_loss': int, 'approved_at': int, 'expires_at': int, 'approved_by': str}


STRONG_RESEND = re.compile(r'다시\s*(?:보내|주세요|주실|부탁|발급|전달)|재전송|재발송|재전달|원본')
CONDITIONAL = re.compile(r'(?:전에는|전엔|전까지는?|되기\s*전에는?)\s*(?:절대\s*|먼저\s*|아직\s*)?(?:결제|구매|송금)(?:를|는|은)?\s*'
                         r'(?:하지\s*않|안\s*하|안\s*해)[가-힣]{0,5}\s*(?=[.!?,\n]|$)')


def gate_text(text):
    """The text v9's re-delivery gate sees: a conditional deferral clause removed, only in an explicit resend request."""
    text = str(text or '')
    return CONDITIONAL.sub(' ', text) if STRONG_RESEND.search(text) else text


def resend_request(text):
    g = gate_text(text)
    return bool(_v9['RESEND'].search(g)) and not _v9['NEGATIVE'].search(g)


def redeliver(args, kit, units, api, now, inbox=None, scan=None, lock=None, audit=None, verify=None):
    """v9 re-delivery, every check unchanged; the buyer's words pass through gate_text first."""
    rows = _v9['read_rows'](_v9['INBOX']) if inbox is None else inbox
    view = [dict(r, text=gate_text(r.get('text'))) if isinstance(r, dict) else r for r in rows]
    return _v9['redeliver'](args, kit, units, api, now, view, scan, lock, audit, verify)


def load_approvals(path=APPROVALS):
    """{unit: entry} from a well-formed file, {} when the file is absent. Raises ValueError when malformed."""
    p = Path(path)
    return parse_approvals(p.read_text(encoding='utf-8')) if p.exists() else {}


def parse_approvals(text):
    doc = json.loads(text)
    if type(doc) is not dict or set(doc) != {'version', 'approvals'} or doc['version'] != 1 or type(doc['approvals']) is not list:
        raise ValueError('approvals: top level must be {"version": 1, "approvals": [...]}')
    out = {}
    for e in doc['approvals']:
        if type(e) is not dict or set(e) != set(FIELDS) or any(type(e[k]) is not t for k, t in FIELDS.items()):
            raise ValueError('approvals: each entry needs exactly ' + ', '.join(FIELDS))
        if e['unit'] not in LOSS_CANDIDATES:
            raise ValueError(f"approvals: {e['unit']} is not a loss-sale candidate")
        if e['unit'] in out:
            raise ValueError(f"approvals: duplicate entry for {e['unit']}")
        if not (0 < e['max_loss'] <= MAX_LOSS_CAP) or e['price'] <= 0 or not e['approved_by'].strip():
            raise ValueError('approvals: price > 0, 0 < max_loss <= cap and approved_by required')
        if not (e['approved_at'] < e['expires_at'] <= e['approved_at'] + MAX_VALIDITY):
            raise ValueError('approvals: expires_at must be after approved_at and within the maximum validity')
        out[e['unit']] = e
    return out


def exception_for(args, units, now, approvals):
    """(units to pass on, applied approval or None). Only the one requested row may change."""
    unit = args.get('unit')
    ap = approvals.get(unit)
    if (ap is None or unit not in LOSS_CANDIDATES or args.get('sku') != ap['sku'] or type(args.get('price')) is not int
            or args['price'] != ap['price'] or not ap['approved_at'] <= now < ap['expires_at']):
        return units, None
    rows = [u for u in units if u.get('unit') == unit and u.get('sku') == ap['sku']]
    if len(rows) != 1:
        return units, None
    eff = dict(rows[0], cost=int(rows[0]['cost']) - ap['max_loss'])
    return [eff if u is rows[0] else u for u in units], ap


def locked_call(args, kit, units, api, now, clock=None, talk=None, inbox=None, scan=None, approvals=None):
    if args.get('mode') == 'redeliver':          # re-delivery never signs
        if inbox is None and not _v9['recording']():
            return _v9['locked_call'](args, kit, units, api, now, clock, talk, inbox, scan)
        return redeliver(args, kit, units, api, now, inbox, scan)
    note = None
    try:
        table = load_approvals() if approvals is None else approvals
    except (ValueError, OSError) as exc:          # fail closed: no exception for any unit
        table, note = {}, f'loss-sale approvals ignored: {exc}'
    use, ap = exception_for(args, units, now, table)
    out = _v9['locked_call'](args, kit, use, api, now, clock, talk, inbox, scan)
    if isinstance(out, dict):
        if ap is not None:
            for k in ('net', 'net_before_storage'):
                if type(out.get(k)) is int:
                    out[k] -= ap['max_loss']          # back to the real net
            if out.get('checkout_jwt'):
                out['loss_exception'] = {'unit': ap['unit'], 'approved_price': ap['price'], 'max_loss': ap['max_loss'],
                                         'expires_at': ap['expires_at']}
        if note:
            out['note'] = note
    return out


def run(args, kit):
    from runpy import run_path
    import httpx
    try:
        api = run_path('tools/reservation_safety/logic.py')
        return locked_call(args, kit, _v9['_v8']['_v7']['get_inventory'](kit), api, int(time.time()), time.time)
    except (KeyError, ValueError, TypeError, OSError, httpx.HTTPError) as exc:
        return {'error': str(exc)}
