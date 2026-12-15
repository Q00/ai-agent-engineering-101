"""egg_catalog_reply v15 = v14 (v13 logic + plain-data texts) with one change to the first-reply rule (user approval
12/08 04:5x): a clear checkout request counts as the purchase decision.

v13 signed in the first answer only with an explicit purchase word (구매 확정/살게요/...). Now, when the message names the
exact product, exactly one grade and exactly the current card price of exactly one listed unit, and clearly asks for the
checkout (결제서 보내/주세요/부탁/발급/주시면, i.e. checkout v9 intent == 'confirm'), it signs in the first answer without
asking the buyer to confirm again. Still never signs on: plain stock/price questions, conditional wording (v13
CONDITIONAL), hold/reserve/pay-later requests (v9 HOLD_ONLY, plus 내일/이따/다음에/입금 예정), cancels (v9 NEGATIVE), a
buyer with an existing reservation (v12 re-delivers the original after the official buyer check instead), a buyer
already quoted a price (v12 path decides, unchanged), several candidates, reserved units. Signing, certified-inventory,
price, expiry, profit/loss-exception, vault and byte-identical delivery checks are v13/v10 unchanged; the v14 texts stay.
No automatic release of any reservation.
"""
import re
from hashlib import sha256
from pathlib import Path

_V14 = Path('a2a-catalog-runtime/v14-plain-data/logic.py')
if sha256(_V14.read_bytes()).hexdigest() != '3f62fdb6e2060fc0854cc4d268006b3ee262beed18c6c5ba9596c6565d735c2c':
    raise ValueError('v14 source digest mismatch')
_v14 = {'__name__': 'egg_catalog_reply_v14'}
exec(compile(_V14.read_bytes(), str(_V14), 'exec'), _v14)
_v13 = _v14['_v13']

REQUEST = re.compile(r'결제서\s*(?:를\s*|도\s*|좀\s*)?(?:보내|주세요|주십시오|부탁|발급|주시면|요청)')
DEFER = re.compile(r'내일|이따가?\s*(?:결제|살|구매)|다음에\s*(?:결제|살|구매)|입금\s*예정|월급|나중에')


def candidate(c, row, now, talk, card, journal):
    """v13 candidate with one change: an explicit purchase word OR a clear checkout request (no deferral)."""
    v9, v8 = c['_v9'], c['_v9']['_v8']
    text = row['text']
    if v9['intent'](text) != 'confirm' or _v13['CONDITIONAL'].search(text) or DEFER.search(text):
        return None
    if not (_v13['BUY_WORDS'].search(text) or REQUEST.search(text)):
        return None
    buyer = row['from']
    listed = [p for p in card.get('products', []) if p.get('quantity') == 1 and type(p.get('price')) is int and p.get('unit')
              and (journal.get(p['unit']) or {}).get('phase') not in ('held', 'issuing', 'delivery_unknown', 'sent')]
    if any(r.get('from') == buyer and isinstance(r.get('ts'), (int, float)) and 0 <= now - r['ts'] <= v8['QUOTE_WINDOW']
           and any(f in str(r.get('reply') or '') for p in card.get('products', []) if type(p.get('price')) is int
                   for f in v8['price_forms'](p['price'])) for r in talk):
        return None
    named = {a for a in v9['amounts'](text) if a >= 1000}
    grades = set(_v13['GRADE'].findall(text))
    if len(named) != 1 or len(grades) != 1:
        return None
    price, grade = next(iter(named)), next(iter(grades))
    cands = [p for p in listed if p['price'] == price and p.get('grade') == grade and _v13['names_item'](text, p)]
    return cands[0] if len(cands) == 1 else None


_v13['candidate'] = candidate
first_reply = _v13['first_reply']
respond = _v13['respond']
run = _v13['run']
