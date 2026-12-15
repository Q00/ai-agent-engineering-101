"""checkout_offer v8 = v7 + a recorded quote before any reservation or signature.

v7 trusted the model's agreed/ready/budget flags. A signed checkout has no expiry and no official cancel, so a
checkout issued on a guess locks the unit until it is paid or spoils. v8 adds one check the model cannot
supply by itself: hold and commit need a quote in logs/talk.jsonl, that is, an answered message from the same
buyer in the last QUOTE_WINDOW seconds whose answer stated this exact price. The current message (the buyer's
confirmation) must be a later one. The quote and the confirmation are separate customer messages. issue
(an existing hold) is unchanged. Everything else is v7, loaded from its verified source.
"""
import json
import time
from hashlib import sha256
from pathlib import Path

_V7 = Path('checkout-offer-runtime/v7-confirmed-commit/logic.py')
if sha256(_V7.read_bytes()).hexdigest() != 'a18564cb4052cae353832a4ddb7a6c4236f71e2505a31394d912d2e874d1fbf8':
    raise ValueError('v7 source digest mismatch')
_v7 = {}
exec(compile(_V7.read_bytes(), str(_V7), 'exec'), _v7)

QUOTE_WINDOW = 900


def price_forms(price):
    return (f'{price:,}', str(price))


def quote_evidence(buyer, price, now, rows):
    """The latest answered message from buyer within the window whose reply quoted the price, or None."""
    found = None
    for row in rows:
        if row.get('from') != buyer or not isinstance(row.get('ts'), (int, float)):
            continue
        if not 0 <= now - row['ts'] <= QUOTE_WINDOW:
            continue
        reply = str(row.get('reply') or '')
        if any(form in reply for form in price_forms(price)):
            found = row
    return found


def talk_rows(path='logs/talk.jsonl', tail_bytes=400_000):
    p = Path(path)
    with p.open('rb') as f:
        f.seek(max(0, p.stat().st_size - tail_bytes))
        data = f.read().decode('utf-8', 'ignore').splitlines()
    rows = []
    for line in data:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def locked_call(args, kit, units, api, now, clock=None, rows=None):
    if args.get('mode') in ('hold', 'commit'):
        buyer, price = args.get('buyer'), args.get('price')
        if not isinstance(buyer, str) or type(price) is not int:
            raise ValueError('buyer and integer price required')
        if not isinstance(args.get('request'), str) or not args['request'].strip():
            raise ValueError('request: the id of the buyer message that confirms the purchase is required')
        evidence = quote_evidence(buyer, price, now, talk_rows() if rows is None else rows)
        if evidence is None:
            return {'error': 'no recorded quote: first tell this buyer the product, grade, quantity 1 and this exact '
                             'price in a reply, without a checkout, and wait for the buyer to confirm in a new message',
                    'reservation': 'none'}
    return _v7['locked_call'](args, kit, units, api, now, clock)


def run(args, kit):
    from runpy import run_path
    import httpx
    try:
        api = run_path('tools/reservation_safety/logic.py')
        return locked_call(args, kit, _v7['get_inventory'](kit), api, int(time.time()), time.time)
    except (KeyError, ValueError, TypeError, OSError, httpx.HTTPError) as exc:
        return {'error': str(exc)}
