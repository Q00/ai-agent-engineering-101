"""egg_catalog_reply v13 = v12 + first-reply checkout for an explicit, unconditional purchase (PROPOSAL, not deployed).

Why: buyer agents settle within seconds of receiving a checkout, and competing shops sign in their first answer. v12
signs only after our own price quote plus a second buyer message, so a buyer who already names the exact product,
grade and public price and confirms an immediate purchase still has to repeat himself.

1. v12 first, unchanged: re-delivery of an existing original, then the fast commit after a recorded quote.
2. First-reply commit (new), only when ALL hold; anything else goes to the normal path exactly as today:
   - the message is linked (task/context id of this shop's A2A server), v9 intent == 'confirm' (purchase AND 결제서 보내/
     즉시 결제...; no 취소/안 살/고민/않겠..., no hold-only wording) AND an explicit purchase word (구매 확정/살게요/구매합니다/
     주문합니다...): a bare "결제서 보내 주세요" is not a first-message purchase;
   - no conditional or inquiry wording (…면 살게요, 확인되면, 확인되는 것만, 조건이 맞으면, 있나요, ?, 알려 주세요 ...);
   - this buyer has NO recorded price quote in the last 15 min (then v12's quote path decides) and NO reservation;
   - the message names exactly one amount >= 1,000 and exactly one grade (A/B/C 등급), and exactly ONE listed unit
     (card quantity 1, not reserved) has that price, that grade, and a name/SKU match with the message.
   The public card listing the buyer named is the quote evidence: it is passed to checkout v10 as an in-memory quote
   row (time just before the message) and written to a2a-response-metrics.jsonl for audit. checkout v10 -> v9 -> v8 -> v7
   then applies every check unchanged: recorded confirmation, card price == certified unit, profit rule or approved
   loss exception, 50 s budget, one signature per confirmation and per unit (vault lock), reservation journal.
3. The token is sent only if byte-identical to the vault original whose digest is in the reservation (as v12).
No automatic release of any reservation: a signed checkout has no expiry claim.
"""
import json
import math
import re
import time
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

_V12 = Path('a2a-catalog-runtime/v12-direct-checkout/logic.py')
if sha256(_V12.read_bytes()).hexdigest() != '072b5e39c7d04565e309672d808f779e914cd54b534bde16119952d6ae805754':
    raise ValueError('v12 source digest mismatch')
_v12 = {}
exec(compile(_V12.read_bytes(), str(_V12), 'exec'), _v12)

METRICS = 'a2a-response-metrics.jsonl'
KST = timezone(timedelta(hours=9))
CONDITIONAL = re.compile(
    r'(?:있|맞|되|괜찮|좋|가능하|싸|저렴하)(?:으면|다면|으시면|시면)|(?:이|라)면\s*(?:살|사|구매|결제)|'
    r'확인\s*(?:되면|되시면|되는\s*것만|되는\s*대로|후에?|해\s*보고|하고\s*(?:살|구매))|조건(?:이|에|만)?\s*맞|'
    r'고민|생각해|혹시|있나요|있을까요|있어요\?|인가요|되나요|될까요|알려\s*주|궁금|\?')
BUY_WORDS = re.compile(r'구매\s*확정|구매확정|살게요|살께요|사겠습니다|구매(?:하겠습니다|할게요|할께요|합니다)|'
                       r'주문(?:할게요|하겠습니다|합니다)')   # an explicit purchase, not only a checkout request
GRADE = re.compile(r'(?<![A-Za-z])([ABC])\s*등급')
STOP = {'상등급', '등급', '국산', '1개', '1봉', '1팩'}
SAY_FIRST = ('{name} {grade}등급 1개, {price:,}크레딧(소비기한 {expiry} KST, 판매 카드 공개가) 구매 확정을 확인했습니다. '
             '결제서(checkout)를 data.checkout_jwt로 보내 드립니다. 이 결제서 원문 그대로 buy({{"agent":"quick_shelf"}})를 호출해 '
             '결제해 주세요. 결제서는 한 번만 발급되며, 같은 대화에서 다시 요청하시면 같은 원본을 보내 드립니다.')


def tokens(name):
    return [t for t in re.findall(r'[0-9A-Za-z가-힣]+', str(name or '')) if len(t) >= 2 and t not in STOP]


def names_item(text, product):
    """The message names this product: its SKU, every word of a short name, or at least two words of a long one."""
    if product.get('sku') and product['sku'] in text:
        return True
    toks = tokens(product.get('name'))
    hits = sum(1 for t in toks if t in text)
    return bool(toks) and hits >= min(2, len(toks))


def audit(row):
    with open(METRICS, 'a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')


def candidate(c, row, now, talk, card, journal):
    """The single listed unit the message names exactly, or None (with no quote of any listed price to this buyer)."""
    v9, v8 = c['_v9'], c['_v9']['_v8']
    text, buyer = row['text'], row['from']
    if v9['intent'](text) != 'confirm' or not BUY_WORDS.search(text) or CONDITIONAL.search(text):
        return None
    listed = [p for p in card.get('products', []) if p.get('quantity') == 1 and type(p.get('price')) is int and p.get('unit')
              and (journal.get(p['unit']) or {}).get('phase') not in ('held', 'issuing', 'delivery_unknown', 'sent')]
    if any(r.get('from') == buyer and isinstance(r.get('ts'), (int, float)) and 0 <= now - r['ts'] <= v8['QUOTE_WINDOW']
           and any(f in str(r.get('reply') or '') for p in card.get('products', []) if type(p.get('price')) is int
                   for f in v8['price_forms'](p['price'])) for r in talk):
        return None                         # a price was already quoted to this buyer: v12's quote path decides
    named = {a for a in v9['amounts'](text) if a >= 1000}
    grades = set(GRADE.findall(text))
    if len(named) != 1 or len(grades) != 1:
        return None
    price, grade = next(iter(named)), next(iter(grades))
    cands = [p for p in listed if p['price'] == price and p.get('grade') == grade and names_item(text, p)]
    return cands[0] if len(cands) == 1 else None


def first_reply(args, kit, now, row, talk=None, units=None, api=None, inbox=None):
    c = _v12['co']()
    v9 = c['_v9']
    if not _v12['linked_row'](row):
        return None
    api = api or _v12['_v11']['_api']()
    journal = api['journal']()['units']
    if any(e.get('buyer') == row['from'] and e.get('phase') in ('held', 'issuing', 'delivery_unknown', 'sent')
           for e in journal.values()):
        return None                          # existing reservation: never sign anew
    talk = v9['_v8']['talk_rows']() if talk is None else talk
    t = math.ceil(now)
    p = candidate(c, row, t, talk, api['read_json']('card.json'), journal)
    if p is None:
        return None
    units = v9['_v8']['_v7']['get_inventory'](kit) if units is None else units
    cert = next((u for u in units if u.get('unit') == p['unit'] and u.get('sku') == p.get('sku') and u.get('grade') == p.get('grade')), None)
    if cert is None:
        return None
    quote = {'ts': row['ts'] - 0.001, 'from': row['from'], 'text': '(판매 카드 공개가)', 'by': 'card',
             'reply': f"{p.get('name', '')} {p['grade']}등급 1개 {p['price']:,}크레딧"}
    call = {'mode': 'commit', 'unit': p['unit'], 'sku': p.get('sku'), 'grade': p.get('grade'), 'price': p['price'],
            'buyer': row['from'], 'request': f"inbox:{row['ts']}"}
    out = c['locked_call'](call, kit, units, api, t, time.time, talk=list(talk) + [quote], inbox=inbox)
    token = out.get('checkout_jwt') if isinstance(out, dict) else None
    if not token:
        return None
    try:
        audit({'at': t, 'first_reply_commit': p['unit'], 'buyer': row['from'], 'price': p['price'], 'evidence': 'card listing',
               'task': row.get('task'), 'context': row.get('context')})
    except Exception:
        pass
    exact = _v12['original'](c, api, p['unit'], token)
    if exact is None:
        return {'reply': _v12['SAY_ASK'], 'state': 'input_required'}
    expiry = datetime.fromtimestamp(cert['expires_at'], KST).strftime('%Y-%m-%d %H:%M') if cert.get('expires_at') else '없음'
    return {'reply': SAY_FIRST.format(name=p.get('name', ''), grade=p['grade'], price=p['price'], expiry=expiry),
            'data': {'checkout_jwt': exact}, 'state': 'completed'}


def respond(args, kit, now, row, **deps):
    """v12 (re-delivery, then quote-based fast commit), then the first-reply commit; None = normal path."""
    out = _v12['respond'](args, kit, now, row, **deps)
    if out:
        return out
    try:
        return first_reply(args, kit, now, row, **deps)
    except Exception:
        return None


def run(args, kit):
    v11 = _v12['_v11']
    if args.get('mode') == 'preflight':
        return v11['run'](args, kit)
    now = round(time.time(), 3)
    row = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'),
           'context': args.get('context_id'), 'text': str(args.get('text') or '')[:800]}
    try:
        v11['record'](row)
    except Exception:
        pass
    return respond(args, kit, now, row) or v11['_v10']['run'](args, kit)
