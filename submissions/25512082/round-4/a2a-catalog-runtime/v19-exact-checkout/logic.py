"""egg_catalog_reply v19 = v17 unchanged + an exact checkout request is answered by the EXISTING first-reply commit,
also after a price quote and with a shelf-life side question (PROPOSAL, sandbox only, not deployed).

Problem seen 12/09 (15:19 서동수 칼국수, 17:34 최인수 냄비+프라이팬, 18:25-18:28 전웅수 탈취제): the buyer sent exactly the
sentence v16 suggests ("<상품> <등급> <가격>크레딧 결제서 보내 주세요"), but v13/v15's first-reply commit is skipped as soon as
ANY listed price was quoted to that buyer in 15 min (v16's own stock list always quotes), and v12's quote path picks the
unit by PRICE ONLY, so a second listed unit with the same price (탈취제 B 8,900 + 총각김치 8,900; 칼국수 C 5,900 + 케이블 A
5,900) makes it refuse. The message then went to the model, which needed 54-170 s and hit checkout v9's 50 s SIGN_BUDGET
('too late ... nothing reserved or signed' -> '시간 제한으로 결제서 발급이 완료되지 않았습니다') or the 80 s A2A wait (바빠서).

v19, before v17 and only when ALL hold (anything else -> v17 exactly as today, nothing recorded twice):
  - no data part; claimed buyer and a task/context id of this shop's server (v12 linked_row);
  - checkout v9 intent == 'confirm' (no 취소/안 살/고민/않겠/보류/hold wording) AND an explicit purchase word or 결제서 request
    (v13 BUY_WORDS / v15 REQUEST), no v15 DEFER (내일/나중에/입금 예정...);
  - no conditional wording (v13 CONDITIONAL's conditional part, v16 COND, any '...면' clause ending, 전에는/전까지, 말까),
    no negotiation (할인/깎/에누리/더 싸게...), no cancel/refund/payment-report/resend/reservation words;
  - a question is allowed only in a clause about shelf life (소비기한/유통기한/남은 기간/연도); any other question -> v17;
  - no quantity above 1 that is not part of the product name;
  - exactly one amount >= 1,000 and exactly one grade, and exactly ONE listed unreserved card unit has that price and
    grade and is named by the text (v13 names_item, or v16 matches on the product name); identical listings may be told
    apart only by the MM/DD of the expiry written in the message;
  - the buyer holds no held/issuing/delivery_unknown/sent reservation (v13 first_reply, unchanged).
Then v13 first_reply (private copy, loaded by digest through v16 -> v15 -> v14) signs through checkout v10 -> v9 -> v8 ->
v7 with every check unchanged (card listing as quote evidence, recorded confirmation = this message, card price ==
certified unit, profit rule / loss exception, cutoff, vault lock, one signature per confirmation and per unit,
reservation journal, byte-identical vault original). Only `candidate` is replaced in that private copy; v17's own chain
is untouched. The message is appended to a2a-inbox.jsonl only when v19 answers (else v17 records it, as today).
Side question: the reply adds the remaining shelf life (from the certified expires_at) of the bought unit and of any
sellable unit the side clause names.

Two or more exact items in one message: checkout v9 refuses a confirmation that names another price, and one
confirmation signs at most one checkout, so the existing path cannot sign either item. v19 answers at once (no model,
no signature) with the matched units and the one-item sentence to send for each, one at a time.
"""
import datetime as dt
import re
import time
from hashlib import sha256
from pathlib import Path

_V17 = Path('a2a-catalog-runtime/v17-name-redeliver/logic.py')
if sha256(_V17.read_bytes()).hexdigest() != 'bfe48a88d0fd008bea9471a1df818e6cb0091220ce08f645491169bd11a3842a':
    raise ValueError('v17 source digest mismatch')
_v17 = {'__name__': 'egg_catalog_reply_v17'}
exec(compile(_V17.read_bytes(), str(_V17), 'exec'), _v17)

_V16 = Path('a2a-catalog-runtime/v16-stock-match/logic.py')
_V16_DIGEST = 'c28ad62c02a66c38b28b32ca57ca5559c32c0c3c767876419210fdbdc3071a99'
_p = {}

KST = dt.timezone(dt.timedelta(hours=9))
ACTIVE = ('held', 'issuing', 'delivery_unknown', 'sent')
COND = re.compile(
    r'(?:있|맞|되|괜찮|좋|가능하|싸|저렴하|남았|남아\s*있)(?:으면|다면|으시면|시면)|(?:이|라)면\s*(?:살|사|구매|결제)|'
    r'확인\s*(?:되면|되시면|되는\s*것만|되는\s*대로|후에?|해\s*보고|하고\s*(?:살|구매))|조건(?:이|에|만)?\s*맞|'
    r'있으면|맞으면|확인되면|확인되는|면\s*살|괜찮으면|가능하면|[가-힣](?:으면|다면|이면|하면|시면|되면|라면|이라면)(?=[\s,.!?~]|$)|'
    r'경우에?만|전에는|전엔|전까지|되기\s*전|말까|할까\s*말|생각\s*중|고민')
NEGOTIATE = re.compile(r'할인|깎|에누리|협상|네고|흥정|더\s*싸|싸게|저렴하게|가격\s*(?:조정|내려|낮춰|맞춰)|빼\s*주')
OTHER = re.compile(r'취소|환불|반품|교환|예약|홀드|잡아|입금|송금|정산|결제\s*(?:했|완료|거절|거부|실패|오류|됐|되었|안\s*(?:돼|됐|되))|'
                   r'다시\s*(?:보내|발급|주)|재전송|재발송|재발급|원본|대신|말고|또는|아니면|불량|파손(?!\s*보상)|보증')
QUESTION = re.compile(r'혹시|있나요|있을까요|있어요\?|인가요|되나요|될까요|알려\s*주|궁금|\?|얼마나|몇\s*(?:일|시간|년)|확인해\s*주')
SIDE = re.compile(r'소비\s*기한|유통\s*기한|기한|남(?:았|은|아\s*있)|연도|몇\s*년|며칠')
QTY = re.compile(r'(?<![xX×*])(?<![xX×*]\s)(?<![\d.,])(\d+)\s*(개|세트|봉|팩|박스|묶음)')
MMDD = re.compile(r'(?<!\d)(\d{1,2})\s*[/.월]\s*(\d{1,2})(?!\d)')

SAY_MULTI = ('요청하신 상품은 모두 지금 판매 가능한 실재고입니다.\n{lines}\n'
             '서명 결제서는 확정 메시지 1개당 상품 1개로만 발급됩니다(결제서 1장 = 상품 1개). 한 메시지에 여러 가격이 있으면 '
             '어느 상품도 발급할 수 없어, 아직 아무것도 예약·서명하지 않았습니다. 먼저 "{first}"라고 보내 주시면 바로 발급해 '
             '드립니다. 다음 상품은 앞 결제서의 결제가 확인된 뒤 같은 형식("{second}")으로 요청해 주세요.')


def chain():
    """Private copy of v16 (-> v15 -> v14 -> v13 -> v12 -> v11, checkout v10 -> v9), loaded by digest."""
    if not _p:
        src = _V16.read_bytes()
        if sha256(src).hexdigest() != _V16_DIGEST:
            raise ValueError('v16 source digest mismatch')
        g = {'__name__': 'egg_catalog_reply_v19_v16'}
        exec(compile(src, str(_V16), 'exec'), g)
        v13 = g['_v15']['_v13']
        _p.update(v16=g, v15=g['_v15'], v13=v13, v12=v13['_v12'], v11=v13['_v12']['_v11'])
    return _p


def clauses(text):
    return [c for c in re.split(r'(?<=[.!?\n,])|(?<=고)\s|(?<=는데)\s|(?<=지와)\s', text) if c.strip()]


def side_sentences(text):
    return [c for c in re.split(r'(?<=[.!?\n])', text) if QUESTION.search(c) and SIDE.search(c)]


def classify(text, co):
    """(amounts, grades) of an exact, unconditional purchase/checkout request, or None (then v17 decides)."""
    p = chain()
    v9, v13, v15 = co['_v9'], p['v13'], p['v15']
    if not isinstance(text, str) or not 6 <= len(text) <= 600 or v9['intent'](text) != 'confirm':
        return None
    if not (v13['BUY_WORDS'].search(text) or v15['REQUEST'].search(text)) or v15['DEFER'].search(text):
        return None
    if COND.search(text) or NEGOTIATE.search(text) or OTHER.search(text):
        return None
    if any(QUESTION.search(c) and not SIDE.search(c) for c in clauses(text)):
        return None
    named = []
    for a in (int((x or y).replace(',', '')) for x, y in v9['AMOUNT'].findall(text)):
        if a >= 1000 and a not in named:
            named.append(a)                  # in message order
    grades = sorted(set(v13['GRADE'].findall(text)))
    if not named or not grades or len(grades) > len(named):
        return None
    return named, grades


def plural(text, name):
    """A quantity above 1 written in the message that is not part of the product's own name."""
    flat = re.sub(r'\s+', '', str(name or ''))
    for m in QTY.finditer(text):
        before = re.sub(r'\s+', '', text[:m.start()])[-1:]          # the quantity counts as part of the name only with
        pack = m.group(2) in ('봉', '팩') and re.sub(r'\s+', '', m.group(0)) in flat   # pack size of the listed item
        if int(m.group(1)) > 1 and not pack and before + re.sub(r'\s+', '', m.group(0)) not in flat:   # its preceding character
            return True
    return False


def named_units(text, price, grades, listed, units):
    p = chain()
    by = {u.get('unit'): u for u in units}
    hits = [q for q in listed if q['price'] == price and q.get('grade') in grades
            and (p['v13']['names_item'](text, q) or p['v16']['matches'](text, {'name': q.get('name'), 'category': (by.get(q['unit']) or {}).get('category')}))]
    if len(hits) > 1:                       # identical listings: only the expiry MM/DD written in the message tells them apart
        days = {(int(a), int(b)) for a, b in MMDD.findall(text)}
        dated = [q for q in hits if (by.get(q['unit']) or {}).get('expires_at')
                 and (lambda d: (d.month, d.day))(dt.datetime.fromtimestamp(by[q['unit']]['expires_at'], KST)) in days]
        hits = dated
    return hits


def listed_now(card, journal):
    return [q for q in card.get('products', []) if q.get('quantity') == 1 and type(q.get('price')) is int and q.get('unit')
            and (journal.get(q['unit']) or {}).get('phase') not in ACTIVE]


def left(exp, now):
    s = max(0, int(exp - now))
    return f'{s // 86400}일 {s % 86400 // 3600}시간'


def expiry_note(text, units, card, state, others, now, skip=()):
    """Remaining shelf life of sellable units that a shelf-life side clause names (deterministic, certified expires_at)."""
    sides = side_sentences(text)
    if not sides:
        return ''
    v16 = chain()['v16']
    out = []
    for r, q in v16['sellable'](units, card, state, others, now):
        if r['unit'] in skip or not r.get('expires_at') or not any(v16['matches'](c, r) for c in sides):
            continue
        out.append(f"{r.get('name')} {r['grade']}등급: 소비기한 {dt.datetime.fromtimestamp(r['expires_at'], KST):%Y-%m-%d %H:%M} KST, "
                   f"현재 기준 약 {left(r['expires_at'], now)} 남음")
    return (' 문의하신 소비기한: ' + '; '.join(out[:3]) + '.') if out else ''


def keep(v11, row):
    try:
        v11['record'](row)
    except Exception:                        # like v13: a failed record never blocks the answer
        pass


def others(api):
    return set(api['read_json']('offers.json')) | set(api['read_json']('offers.archive.json'))


def decide(text, card, state, units, sold, now, co):
    """('sign', listing) | ('multi', [listing, ...]) | None, from the text, card, journal and certified units only."""
    plan = classify(text, co)
    if plan is None:
        return None
    named, grades = plan
    p = chain()
    listed = listed_now(card, state['units'])
    if len(named) >= 2:
        items = [named_units(text, a, grades, listed, units) for a in named]
        if any(len(h) != 1 for h in items) or len({h[0]['unit'] for h in items}) != len(items):
            return None
        sell = {r['unit'] for r, _ in p['v16']['sellable'](units, card, state, sold, now)}
        if any(h[0]['unit'] not in sell or plural(text, h[0].get('name')) for h in items):
            return None
        return 'multi', [h[0] for h in items]
    if len(grades) != 1:
        return None
    hits = named_units(text, named[0], grades, listed, units)
    if len(hits) != 1 or plural(text, hits[0].get('name')):
        return None
    return 'sign', hits[0]


def fast(args, kit, now=None, api=None, units=None, talk=None):
    """The v19 answer, or None (then v17 runs exactly as today)."""
    p = chain()
    v12, v13, v11 = p['v12'], p['v13'], p['v11']
    text, buyer = args.get('text'), args.get('claimed_from')
    now = round(time.time(), 3) if now is None else now
    row = {'ts': now, 'from': buyer, 'task': args.get('task_id'), 'context': args.get('context_id'), 'text': str(text or '')[:800]}
    if args.get('data') or not v12['linked_row'](row) or row['text'] != text:
        return None
    co = v12['co']()
    if classify(text, co) is None:           # pure text check first: no file or network access for other messages
        return None
    api = api or v11['_api']()
    state = api['journal']()
    if any(e.get('buyer') == buyer and e.get('phase') in ACTIVE for e in state['units'].values()):
        return None                          # existing reservation: v17/v12 re-delivery rules decide, never a new signature
    card = api['read_json']('card.json')
    units = v11['inventory'](kit) if units is None else units          # certified inventory, 3 s timeout
    sold = others(api)
    plan = decide(text, card, state, units, sold, now, co)
    if plan is None:
        return None
    if plan[0] == 'multi':
        items = plan[1]
        say = [f"{q['name']} {q['grade']}등급 {q['price']:,}크레딧 결제서 보내 주세요" for q in items]
        lines = '\n'.join(f"- {q['name']} · {q['grade']}등급 · {q['price']:,}크레딧 · 1개" for q in items)
        reply = SAY_MULTI.format(lines=lines, first=say[0], second=say[1])
        reply += expiry_note(text, units, card, state, sold, now)
        keep(v11, row)
        return {'reply': reply, 'state': 'input_required'}
    pick = plan[1]

    def candidate(c, r, t, talk_rows, card_now, journal):
        """The unit chosen above, re-checked against the card/journal first_reply reads (no quote-history rule)."""
        again = [q for q in listed_now(card_now, journal) if q['unit'] == pick['unit'] and q['price'] == pick['price']
                 and q.get('grade') == pick.get('grade') and q.get('sku') == pick.get('sku')]
        return again[0] if r['text'] == text and len(again) == 1 else None

    v13['candidate'] = candidate
    out = v13['first_reply'](args, kit, now, row, talk=talk, units=units, api=api, inbox=[row])
    if not out:
        return None
    keep(v11, row)                           # same inbox record v11/v13 would have written
    cert = next((u for u in units if u.get('unit') == pick['unit']), {})
    if out.get('data') and cert.get('expires_at'):
        out['reply'] += f" 현재 기준 소비기한까지 약 {left(cert['expires_at'], now)} 남았습니다(결제 마감은 소비기한 1시간 전)."
    if out.get('data'):
        out['reply'] += expiry_note(text, units, api['read_json']('card.json'), api['journal'](), others(api), now, skip={pick['unit']})
    return out


SAY_OTHER = ('현재 열려 있는 결제서는 {name} {grade}등급 {price:,}크레딧 1개용입니다. 이 가게는 구매자당 열린 결제서를 1장만 '
             '발급하므로 새 결제서는 발급하지 않았습니다(새 예약·서명 없음). 그 결제서를 먼저 결제하신 뒤 다른 상품을 요청해 '
             '주세요. 같은 결제서가 다시 필요하시면 상품명 없이 "결제서 다시 보내 주세요"라고 말씀해 주세요.')
_msg = {}                                    # the message being answered by run(); the guards act only while it is set


def match_ok(text, listing, grade, price):
    """Guard 1: the unit to be signed is the one the message names (name, and any stated grade / price)."""
    p = chain()
    text = str(text or '')
    if not listing or not (p['v13']['names_item'](text, listing) or p['v16']['matches'](text, {'name': listing.get('name'), 'category': ''})):
        return False
    grades = set(p['v13']['GRADE'].findall(text))
    named = {a for a in p['v12']['co']()['_v9']['amounts'](text) if a >= 1000}
    return (not grades or grade in grades) and (not named or price in named)


def guard_sign(locked_call):
    def call(args, kit, units, api, now, *a, **k):
        if _msg and args.get('mode') != 'redeliver':
            listing = next((q for q in api['read_json']('card.json').get('products', []) if q.get('unit') == args.get('unit')), None)
            if args.get('buyer') != _msg.get('from') or not match_ok(_msg.get('text'), listing, args.get('grade'), args.get('price')):
                return {'error': 'v19 guard: the unit does not match the product/grade/price in the message', 'reservation': 'none'}
        return locked_call(args, kit, units, api, now, *a, **k)
    return call


def conflict(text, entry, card):
    """Guard 2: the message names another product, grade or price than the buyer's reserved unit."""
    p = chain()
    grades = set(p['v13']['GRADE'].findall(text))
    named = {a for a in p['v12']['co']()['_v9']['amounts'](text) if a >= 1000}
    if (grades and grades != {entry.get('grade')}) or (named and named != {entry.get('price')}):
        return True
    own = p['v16']['words']((entry.get('listing') or {}).get('name'))
    return any(q.get('sku') != entry.get('sku') and any(w in text and not any(w in o for o in own) for w in p['v16']['words'](q.get('name')))
               for q in card.get('products', []))            # a distinctive word of another listed product, not part of this one


def guard_redeliver(redeliver):
    def call(args, kit, units, api, now, *a, **k):
        entry = api['journal']()['units'].get(args.get('unit')) if _msg else None
        if entry and conflict(_msg.get('text', ''), entry, api['read_json']('card.json')):
            co = chain()['v12']['co']()
            text = _msg.get('text', '')
            if co['_v9']['intent'](text) == 'confirm' or (_v17['ASK'].search(text) and not co['_v9']['NEGATIVE'].search(text)):
                _msg['conflict'] = entry             # a checkout request for another item: run() answers SAY_OTHER
            return {'error': 'v19 guard: the request names another item than the reserved unit; no re-delivery'}
        return redeliver(args, kit, units, api, now, *a, **k)
    return call


def install():
    """Wrap, in v17's own chain only, the sign call (v12 fast commit and v13 first reply share it) and both re-delivery
    calls (v12 conversation, v17 name); older files unchanged."""
    co = _v17['_v16']['_v15']['_v13']['_v12']['co']()
    for ns, key, wrap in ((co, 'locked_call', guard_sign), (co, 'redeliver', guard_redeliver), (_v17['ns']()['co'], 'redeliver', guard_redeliver)):
        if not getattr(ns[key], 'v19_guard', False):
            ns[key] = wrap(ns[key])
            ns[key].v19_guard = True


def run(args, kit):
    if args.get('mode') == 'preflight':
        return _v17['run'](args, kit)
    try:
        out = fast(args, kit)
        if out:
            return out
    except Exception:
        pass
    try:
        install()
    except Exception:
        return {'defer': True}               # guards unavailable: the model answers, the chain never signs unguarded
    _msg.update({'from': args.get('claimed_from'), 'text': str(args.get('text') or '')})
    try:
        out = _v17['run'](args, kit)
        e = _msg.get('conflict')
        if e and (not isinstance(out, dict) or out.get('defer') or not (out.get('reply') or out.get('data') is not None)):
            name = (e.get('listing') or {}).get('name') or e.get('sku')
            return {'reply': SAY_OTHER.format(name=name, grade=e.get('grade'), price=e.get('price')), 'state': 'input_required'}
        return out
    finally:
        _msg.clear()
