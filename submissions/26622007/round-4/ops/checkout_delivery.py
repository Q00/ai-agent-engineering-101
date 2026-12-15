"""Private checkout reply integrity. JWTs are retained in pending Event memory only."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import base64
import json
import re
import time

HOLD_SECONDS = 300   # Same as the existing private_checkout unit reservation.
DEADLINE = 600
REPLY_MAX = 4000
VISIBLE = 2000       # the customer tool reads only agent_says = said[:2000] (Q00/agent-market house/customer.py)
PER_REPLY = 1        # checkouts in one reply (operator 11/27: one, the rest in the customer's next message)
JWT = re.compile(r'(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)?(?![A-Za-z0-9_-])')


@dataclass(frozen=True)
class Checkout:
    order: str
    token: str = field(repr=False)
    at: float
    note: str = ''          # grade_note() text, written just before this checkout's line

    held_unit: str = ''
    held_until: int = 0
    # P9 / D2-A (survey-fix-1208): the market's original product name, and the price the customer heard before (the
    # price they wrote in this message, else the shop's 안내가) with the reason the signed price differs from it.
    # Words of the reply only; the signed checkout is not changed.
    full_name: str = ''
    quoted: int = 0
    quoted_label: str = ''
    why: str = ''

    @property
    def digest(self):
        return sha256(self.token.encode('ascii')).hexdigest()


def tokens(text):
    return set(JWT.findall(text))


ORDER = re.compile(r'[A-Za-z0-9_-]{1,64}')
SIGNED = re.compile(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')
LABEL_LINE = re.compile(r'(?im)^[ \t]*checkout_jwt\b[^\r\n]*(?:\r?\n|$)')


def clean_reply(text):
    return JWT.sub('', LABEL_LINE.sub('', text)).strip()


AGENT = re.compile(r'[A-Za-z0-9_.-]{1,64}')


def buy_hint(agent):
    """One line under the signed original (check-1510 6-1, 11/27 12:47-14:59: 7 customers copied the ~850-character
    token into buy and were refused "not signed by this shop's wallet", 0/7 after a reissue): the customer tool's buy
    pays the data part when no token is named (house/customer.py 347-352). '' without a plain agent name.
    owner-1202-0910: refusals went on with the data part on every reply (64 conversations 11/27-12/02, ours verify):
    the customer's model still names a copied token; the line says to leave it out and what a copy leads to."""
    if not isinstance(agent, str) or not AGENT.fullmatch(agent) or agent.startswith('eyJ'):
        return ''
    return (f'결제는 buy에 agent: {agent}만 넣으세요. checkout_jwt 칸은 비워 두세요'
            f'(옮겨 적으면 한 글자만 달라도 "가게 지갑 서명이 아니다"로 거절됩니다)')


def compose(text, issued, cancelled, now, agent=None, item_names=None, continuation=False):
    """Keep prose, rebuild the order/token pair from trusted issuance metadata. The signed original opens the reply so
    it is inside the VISIBLE characters the customer reads (PER_REPLY: one a reply); then the buy line (buy_hint, only
    when it and the prose both still fit in VISIBLE: it never pushes the prose's signed price and until out of view),
    prose, the grade note last."""
    active = {c.digest: c for c in issued if c.order not in cancelled and 0 <= now - c.at < HOLD_SECONDS}
    if len({c.order for c in active.values()}) != len(active):
        raise ValueError('duplicate checkout order ids')
    body = clean_reply(text)
    if not active:
        return body[:REPLY_MAX], ()
    lines = [f'checkout_jwt ({c.order}): {c.token}' for c in active.values()]
    orders = [c.order for c in active.values()]
    if len(lines) > PER_REPLY:                  # one checkout a reply (operator 11/27): the rest in the next message
        # checkout_cancel is replaced, not added to, on each reply: the example is the whole list (review 3 I1)
        drop = list(dict.fromkeys([c.order for c in issued if c.order in cancelled] + orders[:-PER_REPLY]))
        raise ValueError(f'한 답장에는 결제서를 {PER_REPLY}장만 넣습니다(지금 {len(lines)}장). 결제서를 새로 만들지 말고 같은 reply에 '
                         f'checkout_cancel 목록만 넣어 바로 다시 보내세요. 1장만 남기고(같은 품목을 다시 냈으면 가장 나중 것, '
                         f'다른 품목이면 손님이 먼저 원한 것) 나머지 order를 빼세요. checkout_cancel은 매번 새 목록으로 바뀌니 '
                         f'이미 넣은 취소 order까지 모두 담은 전체 목록을 넣으세요(예: {drop}). 이 답장의 state는 '
                         f'input_required로 두고, 손님께 나머지는 다음 메시지를 주시면 이어서 결제서를 드린다고 쓰세요(같은 대화로 '
                         f'이어 와야 빼 둔 unit을 바로 다시 낼 수 있습니다)')
    head = lines[0]
    if len(head) > VISIBLE:
        raise ValueError('결제서 줄이 손님 도구가 읽는 답장 앞 2,000자보다 깁니다. 이 결제서는 checkout_cancel로 빼고 손님께 사실대로 말하세요')
    # P9 / D2-A: the original name and the price reason go in only while the signed terms still fit in VISIBLE with
    # the checkout line (the reason before the name); never at the cost of the terms that were there before.
    for extras in (('why', 'full'), ('why',), ()):
        food = grade_free_reply(active.values(), cancelled, now, item_names, continuation, extras)
        canonical = food if food is not None else signed_reply(active.values(), cancelled, now, item_names, extras)
        if canonical is None or len(head) + 2 + len(canonical) <= VISIBLE:
            break
    lead = body
    if canonical is not None:
        # signed terms first, then the shop's own prose (check-0010: replacing the prose lost other items' offers)
        lead = canonical
        body = canonical + ('\n\n' + body if body else '')
    hint = buy_hint(agent)
    if hint and len(head) + 2 + len(hint) + (2 + len(lead) if lead else 0) <= VISIBLE:
        head += '\n\n' + hint
    notes = '\n'.join(c.note for c in active.values() if c.note) if food is None else ''
    rest = REPLY_MAX - len(head) - 2
    if notes and len(body) + 2 + len(notes) <= rest:   # grade notes give way to prose, prose to the originals
        tail = (body + '\n\n' if body else '') + notes
    else:
        tail = body[:rest].rstrip()
    return head + ('\n\n' + tail if tail else ''), tuple(active.values())


def _payload(token):
    try:
        body = token.split('.')[1]
        payload = json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)))
        return payload if isinstance(payload, dict) else {}
    except (ValueError, IndexError):
        return {}


def _ungraded_food(payload):
    signed = payload.get('cert')
    cert = (signed.get('cert') or signed.get('data') or signed) if isinstance(signed, dict) else None
    if not isinstance(cert, dict) or cert.get('kind') != 'food':
        return None
    if cert.get('unit') != payload.get('unit'):
        return {}  # food is known, but neither the grade nor the dates belong to this unit
    return None if cert.get('grade') in ('A', 'B', 'C') else cert


def input_required(state):
    return isinstance(state, str) and state.lower().replace('-', '_').removeprefix('task_state_') == 'input_required'


FOLLOWUP = '이어서 결제서가 필요하면 이 대화에서 말씀해 주세요.'
# check-0010 (11/27 22:22~00:10): with no grade anywhere in the reply, 5/28 food checkouts drew "등급 null·안내 없음"
# refusals (0 paid) against 6/118 while the reply still said the grade. Food certificates carry no grade by market design
# (notes 21·27·51), so the reply names the grade the shop signed into the checkout (claim) and says why the cert is empty.
# owner-1208-1510: 2 of 2 refusals that read this line (039b4e9b 15:05, 2dc8e1a9 09:40) said 'only the shop says B'. The
# rules page (Food: 'The shelf life left is the grade: A plenty, B some, C near its date') makes the expiry on the market-
# signed certificate the grade's evidence, so the line now says so (words only; nothing about the checkout changes).
CERT_RULE = '시장 규칙상 식품 등급은 남은 소비기한으로 정해지므로(A 넉넉·B 어느 정도·C 임박), 시장이 서명한 인증서의 소비기한이 그 등급의 근거예요.'
CERT_GRADE_LINE = '시장 플랫폼 공통 설계상 모든 가게의 식품 인증서에는 소비기한만 기록되고 등급 항목은 비어 있습니다. 위 등급은 가게가 이 결제서에 서명한 값이에요. ' + CERT_RULE
GRADES = ('A', 'B', 'C')


FULL_MAX = 100       # characters of the original name line (cut between words)


def _full_line(checkout, shown):
    """P9 (12/05 17:55 남정욱-3bad: '돼지고기 1kg' was said, '[마녀바스켓] 양념 LA 돼지갈비 1kg' was signed and came): the
    market's own product name of the signed item, one line; '' when unknown or the same as the shown name."""
    n = ' '.join(str(checkout.full_name or '').split())
    if not n or not n.isprintable() or n == shown:
        return ''
    if len(n) > FULL_MAX:
        n = n[:FULL_MAX].rsplit(' ', 1)[0] + '…'
    return f'시장 상품명: {n}'


def _why_line(checkout, price):
    """D2-A (sec-D D2: 63 of 504 checkouts asked at a price the customer had heard were signed at another, mostly the
    regular 3% discount; paid 77.8% against 85.7%): when the signed price differs from the price heard before, one
    line with both and the reason; '' otherwise."""
    q, why = checkout.quoted, ' '.join(str(checkout.why or '').split())
    if type(q) is not int or type(price) is not int or not 0 < q < 10 ** 9 or q == price or not why:
        return ''
    label = checkout.quoted_label if checkout.quoted_label in ('말씀하신 가격', '안내가') else '안내가'
    return f'결제서 가격 {price:,}크레딧은 {label} {q:,}크레딧과 달라요. 이유: {why[:120]}'


def _extra_lines(checkout, payload, shown, extras):
    out = []
    if 'full' in extras:
        out.append(_full_line(checkout, shown))
    if 'why' in extras:
        out.append(_why_line(checkout, payload.get('price')))
    return [x for x in out if x]


def signed_reply(issued, cancelled, now, item_names=None, extras=()):
    """D2-A: a checkout that is not ungraded food (goods, or a certificate with a grade) gets the signed terms in a
    fixed line too: name, signed grade, price, warranty, plus the original name and the price reason (P9). None when
    the payload has no valid price (the reply stays as written)."""
    active = {c.digest: c for c in issued if c.order not in cancelled and 0 <= now - c.at < HOLD_SECONDS}
    if len(active) != 1:
        return None
    checkout = next(iter(active.values()))
    payload = _payload(checkout.token)
    price = payload.get('price')
    if type(price) is not int or not 0 < price < 10 ** 9:
        return None
    sku = payload.get('item')
    name = (item_names or {}).get(sku) if isinstance(sku, str) else None
    name = name if isinstance(name, str) and 0 < len(name) <= 120 and name.isprintable() else None
    terms = [name] if name else []
    if payload.get('claim') in GRADES:
        terms.append(f"{payload['claim']}등급")
    terms.append(f'가격 {price:,}크레딧')
    w = payload.get('warranty_hours')
    if type(w) is int and 0 < w <= 10 ** 4:
        terms.append(f'보증 {w}시간')
    return '\n'.join(['결제서 내용: ' + ' · '.join(terms)] + _extra_lines(checkout, payload, name, extras))


def grade_free_reply(issued, cancelled, now, item_names=None, continuation=False, extras=()):
    """Use only issued terms and the catalog name if the certificate does not state a grade. extras ('full', 'why'):
    the original product name line (P9) and the price reason line (D2-A) right under the terms."""
    active = {c.digest: c for c in issued if c.order not in cancelled and 0 <= now - c.at < HOLD_SECONDS}
    if len(active) != 1:
        return None
    checkout = next(iter(active.values()))
    payload = _payload(checkout.token)
    cert = _ungraded_food(payload)
    if cert is None:
        return None
    unit, sku = payload.get('unit'), payload.get('item')
    name = (item_names or {}).get(sku) if isinstance(sku, str) else None
    terms = [name] if isinstance(name, str) and 0 < len(name) <= 120 and name.isprintable() else []
    claim = payload.get('claim')
    if claim in GRADES:
        terms.append(f'{claim}등급(가게 서명)')
    if isinstance(unit, str) and UNIT.fullmatch(unit):
        terms.append(f"재고 ID {unit}")
    price = payload.get('price')
    if type(price) is int and 0 < price < 10 ** 9:
        terms.append(f'가격 {price:,}크레딧')
    end = cert.get('expires_at')
    if type(end) in (int, float) and 1e9 < end < 1e11 and end > now:
        terms.append(f"소비기한 {kst_when(end, now)}까지")
    text = ' · '.join(terms) or '결제서를 발급했어요.'
    shown = terms[0] if terms and terms[0] == name else None
    text = '\n'.join([text] + _extra_lines(checkout, payload, shown, extras))
    if claim in GRADES and cert:            # {} = the certificate is not this unit's (review M3): no line about it
        text += '\n' + CERT_GRADE_LINE
    if (isinstance(checkout.held_unit, str) and UNIT.fullmatch(checkout.held_unit) and checkout.held_unit != unit
            and type(checkout.held_until) is int and now < checkout.held_until < 1e11):
        text += (f"\n앞서 찾으신 재고 {checkout.held_unit}의 예약은 "
                 f"{kst_when(checkout.held_until, now)}까지예요.")
    if continuation:
        text += '\n' + FOLLOWUP
    return text


def _fields(token, now, continuation):
    """Item, price, signed grade label (claim) and unit next to the unchanged token; for ungraded food also until."""
    pl = _payload(token)
    keys = ('item', 'price', 'claim', 'unit')       # check-0010: the signed claim stays in the data part for food too
    fields = {k: pl[k] for k in keys if k in pl and isinstance(pl[k], (str, int))}
    cert = _ungraded_food(pl)
    if cert is not None:
        end = cert.get('expires_at')
        if type(end) in (int, float) and 1e9 < end < 1e11 and end > now:
            fields['until'] = kst_when(end, now)
        if continuation:
            fields['next_message'] = FOLLOWUP
    return fields


def attach_data(result, attached, cancelled=(), now=None):
    """Also put each attached checkout in the task's artifacts as an A2A data part (11/27 06:40 check): the market's
    customer tool reads only the first 2,000 characters of a reply's text, so a second checkout after the first one's
    grade line never reached it, and a customer that copies an ~850-character token by hand can change it ("not
    signed by this shop's wallet"); the data part is read whole and buy uses it when the customer names no token.
    Each entry is {checkout_jwt, order} plus item, price and unit (and the signed claim) from the same signed payload, so a
    customer with several can tell them apart. A reply that attaches none (all cancelled or past their hold, or any
    other answer: agent_kit_records send_marked) carries {checkouts: [], cancelled: [...]} instead, so the customer's
    last data no longer holds an old token.
    The same signed originals as in the text; nothing else changes. Returns the number of checkouts attached."""
    if not isinstance(result, dict):
        return 0
    now = time.time() if now is None else now
    status = result.get('status')
    continuation = isinstance(status, dict) and input_required(status.get('state'))
    data = [dict(_fields(c.token, now, continuation), checkout_jwt=c.token, order=c.order) for c in attached]
    parts = [{'data': d} for d in data] or [{'data': {'checkouts': [], 'cancelled': sorted(str(o) for o in cancelled)}}]
    if result.get('kind') == 'task':                 # the v0.3 binding names each part's kind
        for p in parts:
            p['kind'] = 'data'
    arts = result.get('artifacts')
    if not isinstance(arts, list):
        arts = result['artifacts'] = []
    # First: buy({agent}) pays the first checkout_jwt in the reply's data and the customer's model sees data[:3] only;
    # the task's stored artifacts (the kit's model data of earlier turns) come back on every answer (review I1).
    arts.insert(0, {'artifactId': 'checkout-' + (str(data[0]['order']) if data else 'none'), 'name': 'checkout', 'parts': parts})
    return len(data)


# 11/28 R4 Top2 (market-domination-astra-1128 2): 37 of 74 first messages that asked for a checkout got a first answer
# without one; most had no stock or a condition not met (as they should), but some offered the exact stocked item and
# only asked "발급해 드릴까요?" (1a370a88 메밀소바, b0615175 커피) and the customer did not come back. A first message
# that asks for the checkout now (not "조건 확인 후 …", "먼저 알려주세요") and a reply that offers one stocked item
# without a substitute word go back once to the model, which issues one checkout only if the unit is exactly what was
# asked (agent_kit_records first_back). Words only; the model still decides.
ASK_NOW = re.compile(r'(?:결제서|checkout|체크아웃)[^.?!\n]{0,30}?(?:부탁|주세요|주시고|주시면|보내|발급해|줘|요청|바랍니다)', re.I)
DEFER = re.compile(r'확인\s*(?:한|하고|후|해\s*보고|되기\s*전|된\s*뒤)|먼저\s*알려|살펴보고|보고\s*나서|그때\s*살|결정하|생각해\s*보')
OFFER = re.compile(r'드릴까요|원하시면|괜찮으시면|말씀해\s*주시면|발급해\s*드릴\s*수\s*있|발급해\s*드리겠|발급해\s*드릴게요')
OTHER = re.compile(r'대신|대체|가장\s*가까운|비슷한|맞지\s*않|아니라|다른\s*(?:상품|규격|품목|단위)|없지만'
                   r'|(?:발급|드릴)\s*수\s*없|권하지\s*않|재고가\s*없|없어(?:요|서)|없습니다|없고|아닙니다|어렵|않겠|못\s*(?:드|하|합)')   # review I3
FIRST_BACK = ("error: not sent. This customer's first message asks for the checkout now, and your reply offers {item} "
              "that this run's stock shows ({count} in stock) without issuing it. If a unit of it is exactly the item, size, "
              "grade and date the customer wrote, issue ONE private_checkout for that unit now (reply_to this message) and "
              "send your reply with it. If it is a substitute, another size, or misses a condition the customer wrote, do not "
              "issue: send this same reply again as it is (it goes this time). Never issue a second checkout for it.")


# 1202 survey-refuse (b) (7f9c71e0 20:07:27 '대체품은 괜찮습니다. 오늘은 안 사겠습니다.' -> 20:07:40 a 3,260 checkout, never
# paid, its unit held meanwhile): a plain no to buying in the customer's message, with no checkout asked for in that
# same message, issues nothing. '괜찮습니다' alone is not a no (it can accept a substitute). A no that is reported
# ('안 사겠다고 했던 ...'), a no to one item next to a checkout ask ('20구는 안 살게요, 10구로 결제서 부탁'), and a later
# yes in the message ('지금은 살게요') are not a no either.
# v2 (scan of all logs: 3 of 9 checkouts the first rule would have held back were paid, ea17d464 '준비해 주세요. 계란 20구는
# 안 살게요', d6254b85, f55b13e8): only a no with nothing else asked in the message - no question, no stock or info ask,
# no checkout word, no '...면' condition before it in its sentence, not a past no ('사지 않았어요').
NO_BUY_WORDS = (r'안\s*(?:사(?:겠|요|려|기로)|살(?:게|래|\s*거|께))|사지\s*않|구매(?:하지|는|를|도)?\s*(?:않|안\s*(?:하|할|함))'
                r'|다음에\s*(?:살|사겠|사러|구매|주문)')
NO_BUY = re.compile(r'(?:' + NO_BUY_WORDS + r')(?!\s*(?:다고|다는|단|던|었|았|라고|라는|란))')
NO_BUY_ANY = re.compile(NO_BUY_WORDS)                    # the same words, reported ones too (not a yes below)
YES_BUY = re.compile(r'(?:살|사)(?:게요|겠습니다|겠어요|래요|ㄹ게요)|구매(?:할|하겠)|주문(?:할|하겠)')
THANKED = re.compile(r'보내\s*주(?:셔서|신|셨)\S*')
ASKS_MORE = re.compile(r'\?|있나|있을까|있는지|있으면|있소|있슈|있어요\s*$|알려\s*주(?:세요|시오|이소|셔유|십시오|실래|시겠|시고|세)'
                       r'|확인(?:해|하여)\s*주|준비해|결제서|checkout|체크아웃|줄\s*수\s*있|주세요|주시오|주이소|주셔유|부탁', re.I)
IF_CLAUSE = re.compile(r'[가-힣]면[\s,]')
# fix-v2 (review-merge-1202 M1): a yes to another item in the same message ('두부로 할게요. 계란은 안 살게요', '그 두부
# 하나만 담아 줘요', '네, 그 두부로요!', '두부 한 팩만 살게요') is not a no. '여기까지/다음으로 할게요', '이만 갈게요' stay nos.
ITEM_YES = re.compile(r'(?<![가-힣])(?!(?:여기|다음|나중|그만|이만|이번|오늘|기회|다음\s*기회)(?:으로|로))[가-힣0-9]+(?:으로|로)\s*'
                      r'(?:할게요|할께요|하겠습니다|하겠어요|할래요|주문|요(?=[\s!.~]|$))'
                      r'|(?<![가-힣])(?!(?:그|이|구경|여기|보기|둘러보기|일단|이번)만)[가-힣0-9]+만\s*(?:담아|주(?:세|시|어|셔)|줘|살게요|사겠|할게요)')
DECLINED_BACK = ("not issued. The customer declined to buy today in this very message ({words}) and asked for nothing "
                 "else in it. Nothing was signed or held. Reply without a checkout and do not say one was issued. A "
                 "re-offer (op declined) may still be said in words with its price; issue a checkout only when they ask "
                 "for it in a later message.")


def declined_now(text):
    """1202 survey-refuse (b): the customer's message says no to buying now, and asks for no checkout in it."""
    t = str(text or '')[:2000]
    m = NO_BUY.search(t)
    if not m or ASK_NOW.search(THANKED.sub('', t)) or ASKS_MORE.search(THANKED.sub('', t)):
        return False
    start = max(t.rfind(c, 0, m.start()) for c in '.!?\n')
    if IF_CLAUSE.search(t[max(start + 1, m.start() - 15):m.start()]):   # the condition right before it, not '..원이면 비싸고'
        return False                                    # 'C등급이면 안 살게요', '없으면 오늘은 안 살게요'
    spans = [x.span() for x in NO_BUY_ANY.finditer(t)]
    if any(not any(a <= y.start() < b for a, b in spans) for y in ITEM_YES.finditer(t)):
        return False                                    # a yes to another item (M1)
    return not any(not any(a <= y.start() < b for a, b in spans) for y in YES_BUY.finditer(t))


def declined_words(text):
    m = NO_BUY.search(str(text or '')[:2000])
    return m.group(0) if m else ''


def buy_now(text):
    """The customer asks for the checkout in this message, not after looking at the terms first."""
    t = str(text or '')[:2000]
    return bool(ASK_NOW.search(t)) and not DEFER.search(t)


# 11/28 v14 review I1 + live first_reply_checkout_back 11/29 (8 sent back, 7 still waiting on the customer): a reply
# that still asks the customer something - which one (m0fdc74 "어느 쪽을 원하시면 … 선택하시면", B and C tofu both under
# 12 h; the back made the model issue B before the customer chose), whether a substitute or an unverified condition is
# fine ("이 상품으로 괜찮으시면 말씀해 주세요", "확인할 수 없습니다"), or any other question - goes as written, never back.
# A unit under 12 h is issued only after the customer agrees (sales 1/3, 70c085af): a date/hour under 12 h ahead in the
# reply is a question left too. Only a plain offer of the stocked item ("발급해 드릴까요?", "원하시면 말씀해 주세요")
# goes back.
PENDING = re.compile(r'괜찮으(?:시면|실까요|세요|신가요|시겠|실지|신지|시다면)|괜찮을까요|괜찮나요|(?:이어도|여도|라도)\s*(?:괜찮|되|상관)'
                     r'|어느\s*(?:쪽|것|걸|상품|단위|등급|제품|거)|어떤\s*(?:것|걸|쪽|상품|단위|등급|규격|제품|거)|선택(?:하시|해\s*주)|골라\s*주'
                     r'|확인(?:할|해\s*드릴)?\s*수\s*없|확인(?:되지|이\s*안|이\s*어렵)|알\s*수\s*없|맞는지|맞으신지|맞으(?:실까요|신가요)|동의|몇\s*(?:개|팩|봉|병|마리|단|모|kg|g)'
                     # review c1130 I1: under 12 h in any wording - 약 3.9시간, 11.3시간, 3시간 4분, 40분 남았, 12시간 이내
                     r'|(?<![\d.])(?:\d|1[01])(?:\.\d+)?\s*시간(?!\s*(?:이상|넘|초과|넉넉))'
                     r'|(?<![\d.])\d{1,3}\s*분\s*(?:미만|안|남|이내|뒤|후|정도|가량|쯤)|12\s*시간\s*(?:미만|이내|안|이하|내)|임박')
WHEN = re.compile(r'(?<!\d)(1[0-2]|0?[1-9])/([0-3]?\d)\s+([0-2]?\d):([0-5]\d)')
# 11월 30일 08:40, 11월 30일 오후 3시; 오늘/내일 08:40, 오늘 밤 9시 (review c1130 I1)
WHEN_KO = re.compile(r'(?<!\d)(1[0-2]|0?[1-9])\s*월\s*([0-3]?\d)\s*일(?:\s*\(?[월화수목금토일]\)?)?\s*'
                     r'(오전|오후|아침|새벽|낮|저녁|밤)?\s*([0-2]?\d)\s*(?::\s*([0-5]\d)|시)')
WHEN_DAY = re.compile(r'(오늘|내일|금일|명일)\s*(오전|오후|아침|새벽|낮|저녁|밤)?\s*([0-2]?\d)\s*(?::\s*([0-5]\d)|시)')
PM = ('오후', '저녁', '밤', '낮')
NEAR_H = 12


def _hour(h, part):
    h = int(h)
    if part in PM and h < 12 and not (part == '낮' and h >= 11):
        h += 12
    return h


def _soon(r, now):
    """A date-hour in the reply (MM/DD HH:MM, KST) between now and NEAR_H hours ahead."""
    t = datetime.fromtimestamp(now, KST)
    near = lambda at: now - 600 <= at <= now + NEAR_H * 3600
    days = [(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))) for m in WHEN.finditer(r)]
    days += [(int(m.group(1)), int(m.group(2)), _hour(m.group(4), m.group(3)), int(m.group(5) or 0)) for m in WHEN_KO.finditer(r)]
    for mo, d, h, mi in days:
        for y in (t.year - 1, t.year, t.year + 1):     # 12/31 asked on 01/01 and the other way round
            try:
                if near(datetime(y, mo, d, h, mi, tzinfo=KST).timestamp()):
                    return True
            except ValueError:
                continue
    for m in WHEN_DAY.finditer(r):
        base = t + timedelta(days=0 if m.group(1) in ('오늘', '금일') else 1)
        try:
            at = base.replace(hour=_hour(m.group(3), m.group(2)), minute=int(m.group(4) or 0), second=0, microsecond=0)
        except ValueError:
            continue
        if near(at.timestamp()):
            return True
    return False


def pending(reply, now=None):
    """The reply still waits on the customer: a choice, a confirmation, a condition it could not check, a question
    other than the offer itself, or a unit under 12 h."""
    r = str(reply or '')[:4000]
    if PENDING.search(r):
        return True
    for s in re.split(r'(?<=[?？])|[.!。\n]', r):
        if ('?' in s or '？' in s) and not OFFER.search(s):
            return True                                 # another question ("마음에 드는 걸 찾으셨어요?")
    try:
        return _soon(r, time.time() if now is None else now)
    except (OverflowError, OSError, ValueError):
        return True                                     # unreadable: as written


def offered_not_issued(reply, now=None):
    """The reply offers a checkout to come ("발급해 드릴까요?", "원하시면 말씀해 주세요"), no substitute / nearest item,
    and nothing left to ask the customer."""
    r = str(reply or '')[:4000]
    return bool(OFFER.search(r)) and not OTHER.search(r) and not pending(r, now)


UNIT = re.compile(r'u-[0-9a-f]{6,32}')
KST = timezone(timedelta(hours=9))


def kst_when(t, now=None, clock='%H:%M'):
    """P5 (survey-fix-1208, 12/05 16:24 전세연-5774: '01/02 05:22까지' and the customer asked which year): one date
    format for every place that shows a signed time to a customer. 'MM/DD HH:MM KST' when the time falls in the
    current KST year (now), else 'YYYY/MM/DD HH:MM KST'. The same function, byte for byte in its output, is in
    tools_src/check_item_inventory (a forged tool cannot import this module; test_checkout_delivery compares them);
    agent_kit_records imports this one. Customers compare these strings word for word, so all places use it."""
    d = datetime.fromtimestamp(t, KST)
    n = datetime.fromtimestamp(time.time() if now is None else now, KST)
    return d.strftime(('%m/%d ' if d.year == n.year else '%Y/%m/%d ') + clock + ' KST')


def grade_note(order, ev, now):
    """One line from checked fields of the market-signed food certificate (private_checkout grade_evidence), in a
    fixed template: no tool text reaches the customer. '' when anything does not check; it never raises."""
    try:
        if not isinstance(ev, dict) or not isinstance(order, str) or not ORDER.fullmatch(order):
            return ''
        unit, claim, sa, ea = ev.get('unit'), ev.get('claim'), ev.get('supplied_at'), ev.get('expires_at')
        if not (isinstance(unit, str) and UNIT.fullmatch(unit) and claim in ('A', 'B', 'C')
                and all(type(x) in (int, float) and 1e9 < x < 1e11 for x in (sa, ea)) and sa < ea):
            return ''
        day = lambda t: kst_when(t, now)
        if ea <= now:                                # already past: no line that says time is left (review 3 M4)
            return ''
        sold, ends, hours = day(sa), day(ea), int((ea - now) // 3600)
    except Exception:                                # a note never stops the checkout itself
        return ''
    d, h = divmod(hours, 24)
    left = ('1시간 미만' if hours < 1 else f'약 {hours}시간' if hours < 48 else f'약 {d}일' + (f' {h}시간' if h else ''))
    # short and plain (operator 11/27): the customer reads only the first 2,000 characters; no 'null', no rules text
    return (f'등급 근거: 시장 규칙상 식품 등급은 남은 소비기한입니다. 이 결제서에 든 시장 서명 인증서에 입고 {sold}, '
            f'소비기한 {ends}까지({left} 남음)가 적혀 있고, 가게가 밝힌 등급은 {claim}등급입니다.')


def key(row, digest_field='digest_hex'):
    return row.get('task'), row.get('message_id'), row.get(digest_field)


RECEIPT_GRACE = 1500  # s: max wait for 10-min payment_ledger reconcile when HTTP handoff succeeded


def overdue(checkouts, sends, now, *, reconciled_at=None, receipt_grace=RECEIPT_GRACE):
    """Distinguish a missing local handoff from one without independent receipt evidence.
    When HTTP handoff succeeded (`timely`) and `reconciled_at` is supplied (latest payment_ledger reconcile ts),
    defer `receipt_unconfirmed` until reconcile has covered `issued_at + DEADLINE` (bounded by `receipt_grace`)
    so sealed sales written by the 10-minute payment_ledger cron do not fire false alarms at the 10-minute mark."""
    resolved = {key(row) for row in checkouts if row.get('event') == 'delivery_waived'}
    recorded = {key(row) for row in checkouts if row.get('event') == 'delivery_overdue'}
    handoffs, settlements = {}, {}
    for row in sends:
        if row.get('kind') == 'checkout_asgi_handoff' and isinstance(row.get('ts'), (float, int)):
            k = key(row, 'checkout_hash')
            handoffs[k] = min(row['ts'], handoffs.get(k, row['ts']))
    for row in checkouts:
        if row.get('event') == 'settled' and isinstance(row.get('ts'), (float, int)):
            k = row.get('order'), row.get('digest_hex')
            settlements[k] = min(row['ts'], settlements.get(k, row['ts']))
    for row in checkouts:
        k = key(row)
        at = row.get('issued_at')
        if (row.get('event') != 'delivery_bound' or not all(k) or not isinstance(at, (int, float))
                or now - at < DEADLINE or k in resolved or k in recorded):
            continue
        sent_at = handoffs.get(k)
        timely = sent_at is not None and at <= sent_at <= at + DEADLINE
        paid_at = settlements.get((row.get('order'), row['digest_hex']))
        if timely and paid_at is not None and paid_at >= at:
            continue  # exact body handoff + authenticated checkout use (sealed sales may sync past DEADLINE)
        if (timely and paid_at is None and isinstance(reconciled_at, (int, float))
                and not isinstance(reconciled_at, bool)
                and reconciled_at < at + DEADLINE and now - at < receipt_grace):
            continue  # wait for payment_ledger reconcile to cover DEADLINE before raising receipt_unconfirmed
        recorded.add(k)
        yield {**row, 'delivery_status': 'receipt_unconfirmed' if timely else 'no_timely_handoff'}


def unbound(checkouts, now):
    """Only issuances after this feature first activated; historical logs have no inquiry id."""
    starts = [r['ts'] for r in checkouts if r.get('event') == 'delivery_tracking_started'
              and isinstance(r.get('ts'), (int, float))]
    if not starts:
        return
    bound = {(r.get('order'), r.get('digest_hex')) for r in checkouts
             if r.get('event') in ('delivery_bound', 'delivery_unbound')}
    for r in checkouts:
        at = r.get('ts')
        k = r.get('order'), r.get('digest_hex')
        if (r.get('event') == 'issued' and all(k) and k not in bound and isinstance(at, (int, float))
                and int(min(starts)) <= at <= now - DEADLINE):
            bound.add(k)
            yield r
