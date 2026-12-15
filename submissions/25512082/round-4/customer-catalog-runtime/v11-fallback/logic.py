"""customer_catalog v11 = v10 unchanged (hash-pinned) + one fallback when a query finds nothing at all.
12/08 00:18 miss: '실내용 탈취제' found 0 because v10 needs every word in the product name ('코코도르 섬유 향기 탈취제').
Fallback (only when v10 returns available=0, unavailable=0, reserved=0 for that query):
  1. a whole-word synonym (휴지/화장지/두루마리/티슈 -> 크리넥스, 달걀 -> 계란, 백미/햅쌀 -> 쌀, 방향제 -> 탈취제)
  2. the head noun: the last word with 2+ Hangul letters and no digits (units like 5kg/24롤 are never used alone).
The grade suffix ('B등급') is kept, reservations/blocking/expiry rules are v10's own (the fallback is just another v10 lookup),
and the exact-match answer stays v10's (available=0, so brand-specific asks are not silently substituted);
the same-kind sellable units are added as 'alternatives' {matched_by, items, note} so the reply can offer them by their real names."""
import re as _re
from hashlib import sha256 as _sha256
from pathlib import Path as _Path

_p = 'customer-catalog-runtime/v10-unit-status/logic.py'
_s = _Path(_p).read_bytes()
if _sha256(_s).hexdigest() != 'f3748ee5907235dca8916eb4dde52c023c7ee12067ab4ba03a73bdd1db934e90':
    raise ValueError('digest')
exec(compile(_s, _p, 'exec'))

_v10_lookup = lookup
SYNONYMS = {'휴지': '크리넥스', '화장지': '크리넥스', '두루마리': '크리넥스', '두루마리휴지': '크리넥스', '롤휴지': '크리넥스', '티슈': '크리넥스',
            '달걀': '계란', '백미': '쌀', '햅쌀': '쌀', '방향제': '탈취제'}
FALLBACK_NOTE = ('요청한 표현과 정확히 같은 상품은 없음(available=0). alternatives.items는 같은 종류의 판매 가능 재고: '
                 '"정확히 그 상품은 없고 대신 [실제 상품명·등급·가격·기한]이 있다"고 안내하고, 고객이 그 상품명으로 구매 확정할 때만 결제서.')


def fallbacks(query):
    q = GRADE_SUFFIX.search(query)
    suffix = query[q.start():] if q else ''
    name = query[:q.start()].strip() if q else query
    words = name.split()
    out = [SYNONYMS[key(w)] + suffix for w in words + [name] if key(w) in SYNONYMS]
    heads = [w for w in words if len(_re.findall(r'[가-힣]', w)) >= 2 and not _re.search(r'\d', w)]
    if len(words) > 1 and heads:
        out.append(heads[-1] + suffix)
    return [f for f in dict.fromkeys(out) if key(f) != key(query)]


def lookup(queries, units, card, state, offers, now):
    matches = _v10_lookup(queries, units, card, state, offers, now)
    for m in matches:
        if m.get('available') or m.get('unavailable') or m.get('reserved'):
            continue
        for f in fallbacks(m['query']):
            r = _v10_lookup([f], units, card, state, offers, now)[0]
            if r.get('available'):
                m['alternatives'] = dict(matched_by=f, items=r['items'], note=FALLBACK_NOTE)
                break
    return matches
