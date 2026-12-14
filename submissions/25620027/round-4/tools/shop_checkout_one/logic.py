"""134: one checkout per reply, the rest one at a time.

The market customer's buy tool pays the FIRST checkout_jwt of the last reply when only the shop name is given.
Any other checkout has to be copied by the customer's model (about 880 characters) and fails as
"not signed by this shop's wallet". So a reply carries one checkout; the other items are named in a line and
issued, first in the list, when the customer says '다음 결제서'.

narrow() runs on offers accepted by the final guard, advance() on the incoming turn. Neither signs, prices or pays.
narrow() only removes extra checkouts from data, frees their 10-minute holds and edits reply lines."""
import base64
import fcntl
import json
import re
import time
from pathlib import Path

MARK = 'one-checkout-134.json'
WARN = 'copy-warning-134.json'
PENDING = 'next-checkout-134.json'
LOG = 'one-checkout-134.jsonl'
TTL = 900
NEXT = re.compile(
    r'(?:다음\s*(?:결제서|품목)|나머지\s*결제서)(?:를|을)?'
    r'(?:\s*(?:보내\s*|발급\s*(?:해\s*)?)?(?:주세(?:요|욧)|부탁(?:해요|드립니다)))?[.!]*'
)
NEXT_ITEM = '_checkout_one_next_134'
# c134: customers write '<item> 잘 샀습니다. 다음 결제서 부탁드려요' - the request sits inside a longer turn.
# Allow-list only (12/08 review): a turn is a next-checkout request when one sentence is EXACTLY an explicit request
# and every other sentence is a plain 'paid' statement or thanks.  Anything else keeps the live behaviour.
ASK_END = r'(?:주세요|주이소|주십시오|줘요|부탁(?:해요|합니다|드려요|드립니다))'
NEXT_REQUEST = re.compile(
    r'(?P<pre>(?:[가-힣A-Za-z0-9]+\s+){0,3}?)'
    r'(?:(?:다음|나머지)\s*(?:품목\s*)?(?:결제서|품목)(?:를|을|도)?|결제서(?:만|를|도)?\s*다음으로)\s*'
    r'(?:(?:보내|발급해)\s*)?' + ASK_END + r'[.!~]*')
PAID_DONE = re.compile(
    r'(?:[가-힣A-Za-z0-9]+\s+){0,3}?(?:잘\s*|이미\s*|방금\s*)?'
    r'(?:샀습니다|샀어요|구매했습니다|구매했어요|결제\s*(?:했습니다|했어요|완료했습니다|완료했어요|완료|마쳤습니다|마쳤어요))[.!~]*')
THANKS = re.compile(r'(?:네|감사합니다|고맙습니다|좋아요|좋습니다|알겠습니다)[.!~]*')
TROUBLE = re.compile(r'실패|오류|거절|안\s*(?:돼|됐|되|왔)|못\s*(?:했|해|받)|다시|문제|에러|환불|다르게|잘못|틀리|틀렸')
# c134 v3: one information request may ride along ('남은 기한과 보증 조건도 알려주세요', '최종 금액도 알려주이소').
# It is carried into the rewritten request so the reply can answer it.  Nothing that refuses, reports trouble or asks when.
INFO = re.compile(r'[^.?!\n]{0,80}?(?:알려|확인해|말씀해)\s*(?:주세요|주이소|주십시오|줘요)[.!~]*')
INFO_TOPIC = re.compile(r'기한|보증|금액|가격|수수료|등급|맞는지|얼마|원산지|용량|중량')
INFO_BAD = re.compile(r'안\s|말고|보내지|주지|취소|필요\s*없|빼|언제|왜|환불|실패|오류|거절|결제서[가는]|다시\s*(?:왔|나왔|보냈|온)|못|[A-Za-z]\d|G[0-9a-f]{8}')
PRE_FILLER = {'말씀하신', '아까', '그럼', '그러면', '이제', '네', '안내하신'}
JOSA = re.compile(r'(?:은|는|이|가|을|를|도|만|으로|로|의)$')
SENTENCE = re.compile(r'[^.?!\n]+[.?!]*')
REBUY = re.compile(r'하나\s*더|한\s*개\s*더|한\s*번\s*더|또\s*(?:사|주)|추가로|더\s*(?:살|사고|주세요)')
PRICE = re.compile(r'(?<!\d)(\d+(?:,\d{3})*)\s*(?:원|credits)', re.I)
ORDER_QTY = re.compile(r'(?<![\d.])(?:[1-9]\d*|한|두|세|네)\s*(?:개|팩|판|봉|포대|상자|병|단|통)(?=$|[^가-힣]|(?:도|만|은|는|을|를|에|으로|로)(?=$|[^가-힣]))')
CLAUSE_SPLIT = re.compile(r'[,.;](?!\d)|\n|\s+(?:그리고|또한)\s+')
SKU = re.compile(r'(?<![A-Za-z0-9_])G[0-9a-f]{8}(?![A-Za-z0-9_])', re.I)
GRADE = re.compile(r'[ABC]\s*등급')
GRADE_CHOSEN = re.compile(r'(?<![A-Za-z0-9])[ABC]\s*(?:등급|급|으로|로|만|부터|가|는)(?![A-Za-z0-9])', re.I)

WARNING = '결제할 때 결제서 문자열을 직접 넣으면 한 글자만 달라도 서명 불일치로 거절됩니다. 가게 이름만 지정해 주세요.'


def payload(token):
    part = token.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))


def tokens(data):
    if isinstance(data, list):
        for row in data:
            yield from tokens(row)
    elif isinstance(data, dict):
        for key, value in data.items():
            if key == 'checkout_jwt':
                yield value
            elif isinstance(value, (list, dict)):
                yield from tokens(value)


def read(path, default):
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def save(path, value):
    part = path.with_suffix('.new134')
    part.write_text(json.dumps(value, ensure_ascii=False) + '\n')
    part.replace(path)


def pending_key(args):
    who, task = args.get('claimed_from'), args.get('task_id')
    if isinstance(who, str) and who.strip() and isinstance(task, str) and task.strip():
        return json.dumps([who, task], ensure_ascii=False, separators=(',', ':'))
    return None


def terms_from(text, sku, catalog, offered_skus):
    # Attribute a clause using either the explicit SKU or a word unique to that catalog item.
    name_words = set(re.findall(r'[가-힣]{2,}', str((catalog.get(sku) or {}).get('name') or '')))
    other_words = {word for other in offered_skus if other != sku
                   for word in re.findall(r'[가-힣]{2,}', str((catalog.get(other) or {}).get('name') or ''))}
    aliases = name_words - other_words
    # Split a tight Korean conjunction only before a known offered item.
    # Keep its own grade, quantity, price and trailing conditions together.
    labels = set()
    for item in offered_skus:
        labels.add(item)
        labels.update(re.findall(r'[가-힣]{2,}', str((catalog.get(item) or {}).get('name') or '')))
    if labels:
        subjects = '|'.join(re.escape(word) for word in sorted(labels, key=lambda word: (-len(word), word)))
        text = re.sub(r'(?<=[가-힣])(?:와|과)\s+(?=(?:'+subjects+r'))', ', ', text, flags=re.I)
    clauses = CLAUSE_SPLIT.split(text)
    matches = [index for index, part in enumerate(clauses) if sku.casefold() in part.casefold()
               or any(word in part for word in aliases)]
    if len(matches) == 1:
        index = matches[0]
        clause = clauses[index].strip()
        for suffix in clauses[index + 1:]:
            if not re.match(r'\s*(?:남은\s*기한|유통기한|소비기한|포장|인증서|보증)', suffix):
                break
            if SKU.search(suffix) or any(word in suffix for word in other_words):
                break
            clause += ', ' + suffix.strip()
        if any(m[0].casefold() != sku.casefold() for m in SKU.finditer(clause)):
            return None
        return clause
    return None


def pending_item(claim, catalog, text, offered_skus):
    sku = claim['item']
    terms = terms_from(text, sku, catalog, offered_skus)
    grade = claim.get('claim') or claim.get('grade')
    price = claim['price']
    if not terms or grade not in ('A', 'B', 'C') or type(price) is not int:
        return None
    if re.search(r'안\s*(?:살|삽|돼)|보류|결제서.{0,7}(?:말고|보내지)|물어본|확인\s*(?:후|한\s*뒤)', terms):
        return None
    exact = {int(value.replace(',', '')) for value in PRICE.findall(terms)}
    if exact and exact != {price}:
        return None
    grades = {g.upper() for g in re.findall(r'([ABC])\s*등급', terms, re.I)}
    if grades and grade not in grades:
        return None
    qty = ORDER_QTY.search(terms)
    return {'sku': sku, 'name': str((catalog.get(sku) or {}).get('name') or sku),
            'grade': grade, 'price': price, 'terms': terms, 'quantity': qty[0] if qty else None}


def grade_choices(kept, pending, text):
    """Show alternate grades which passed the final guard for the same single item."""
    grade = kept.get('claim') or kept.get('grade')
    if (grade not in ('A', 'B') or type(kept.get('price')) is not int
            or GRADE_CHOSEN.search(text) or PRICE.search(text) or ORDER_QTY.search(text)):
        return None, pending
    choices = [item for item in pending if item['sku'] == kept['item']
               and item['grade'] in ('A', 'B') and item['grade'] != grade]
    if not choices:
        return None, pending
    other = min(choices, key=lambda item: item['price'])
    line = (f"{other['name']} 등급별 확인가 · {grade} {kept['price']:,}원(첨부 결제서) / "
            f"{other['grade']} {other['price']:,}원(선택 시 재확인)")
    return line, [item for item in pending if item['sku'] != kept['item']]


def pending_for(root, who, now):
    book = read(root / PENDING, {})
    row = book.get(who)
    if not isinstance(row, dict) or now - row.get('at', 0) > TTL or not row.get('items'):
        return []
    return row['items']


def set_pending(root, who, items, now):
    with (root / 'next-checkout-134.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        book = {k: v for k, v in read(root / PENDING, {}).items()
                if isinstance(v, dict) and now - v.get('at', 0) <= TTL}
        if items:
            book[who] = {'at': now, 'items': items}
        else:
            book.pop(who, None)
        save(root / PENDING, book)


def release(root, units, task, now):
    freed = []
    with (root / 'checkout-reservations.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        holds = read(root / 'checkout-reservations.json', {})
        for unit in units:
            hold = holds.get(unit)
            if isinstance(hold, dict) and hold.get('task') == task:
                del holds[unit]
                freed.append(unit)
        if freed:
            save(root / 'checkout-reservations.json', holds)
    return freed


def next_line(item):
    # price before grade on purpose: the wrapper drops lines that read "<grade> ... <price>" as unsigned offers
    return (f"다음 품목: {item['name']} · {item['price']:,}원 · {item['grade']}등급. "
            "위 결제를 마친 뒤 '다음 결제서'라고 말씀하시면 같은 조건으로 확인해 드립니다.")


def info_part(text):
    """The allow-listed information sentences of a turn (c134 v3)."""
    return [part.strip() for part in SENTENCE.findall(text)
            if INFO.fullmatch(part.strip()) and INFO_TOPIC.search(part) and not INFO_BAD.search(part)]


def next_request(text):
    """The word(s) before '다음 결제서' when the turn is an allow-listed request, else None.

    Allowed: one or more sentences that are exactly '[<=2 words] 다음/나머지 (품목) 결제서/품목 [보내] 주세요/부탁드려요',
    or '… 결제서만 다음으로 보내 주세요'; every other sentence a plain paid statement or thanks; no trouble words."""
    info = info_part(text)
    rest = ' '.join(part for part in SENTENCE.findall(text) if part.strip() not in info)
    if TROUBLE.search(rest) or '?' in text:
        return None
    found = None
    for part in SENTENCE.findall(text):
        part = part.strip()
        if not part or part in info:
            continue
        match = NEXT_REQUEST.fullmatch(part)
        if match and found is None:
            found = match.group('pre').split()
        elif not (PAID_DONE.fullmatch(part) or THANKS.fullmatch(part)):
            return None
    return found


def paid_said(text):
    """A plain 'paid' sentence ('고등어 잘 샀습니다', '결제 완료했습니다') and no trouble anywhere in the turn."""
    return not TROUBLE.search(text) and any(PAID_DONE.fullmatch(part.strip()) for part in SENTENCE.findall(text))


def named_item(items, words):
    """The waiting item named by an exact word before '다음 결제서'.  None: no name given.  False: a word names no
    single waiting item (the customer means something else - keep the live behaviour)."""
    names = [{w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}', str(item.get('name') or ''))} | {item['sku']} for item in items]
    chosen = None
    for word in words:
        word = JOSA.sub('', word) if word not in PRE_FILLER else ''
        if not word or word in PRE_FILLER:
            continue
        hits = [item for item, ws in zip(items, names) if word in ws]
        if len(hits) != 1 or (chosen is not None and hits[0] is not chosen):
            return False
        chosen = hits[0]
    return chosen


def waiting_ticket(tickets, waiting):
    """The signed ticket for a waiting item: same grade and price, then same grade at a new price."""
    claims = [(ticket, payload(ticket['checkout_jwt'])) for ticket in tickets]
    for exact in (True, False):
        for item in waiting:
            for ticket, claim in claims:
                grade = claim.get('claim') or claim.get('grade')
                if claim.get('item') == item['sku'] and grade == item['grade'] and grade in ('A', 'B') and (
                        not exact or claim.get('price') == item['price']):
                    return ticket
    return None


def advance(args, root=None, now=None):
    """'다음 결제서' -> a plain request for the first waiting item, so the normal path issues it."""
    root = Path('state') if root is None else root
    if not (root / MARK).is_file():
        return args
    key = pending_key(args)
    text = str(args.get('text') or '').strip()
    now = int(time.time()) if now is None else int(now)
    if not key:
        return args
    words = [] if NEXT.fullmatch(text) else next_request(text)
    if words is None:
        return args
    items = pending_for(root, key, now)
    if not items:
        return args
    item = named_item(items, words)
    if item is False:
        return args
    item = item or items[0]
    # Price and signed grade are pinned; retain the customer's product-specific wording.
    asked = '' if NEXT.fullmatch(text) else ' '.join(info_part(text))
    return {**args, NEXT_ITEM: item,
            'text': f"{item['name']} ({item['sku']}) {item['grade']}등급 {item['price']:,}원 결제서 보내 주세요. {item['terms']}"
                    + (f" {asked}" if asked else '')}


def matches_request(claim, request):
    return ((claim.get('item'), claim.get('claim') or claim.get('grade'), claim.get('price'))
            == (request['sku'], request['grade'], request['price']))


def narrow(result, args, catalog=None, root=None, now=None):
    root = Path('state') if root is None else root
    one, warn = (root / MARK).is_file(), (root / WARN).is_file()
    if not (one or warn) or not isinstance(result, dict) or not isinstance(result.get('data'), dict):
        return result
    data = result['data']
    tickets = [t for t in data.get('checkout_jwts') or [] if isinstance(t, dict) and isinstance(t.get('checkout_jwt'), str)]
    reply = result.get('reply')
    if not tickets or not isinstance(reply, str):
        return result
    now = int(time.time()) if now is None else int(now)
    task = args.get('task_id')
    key = pending_key(args)
    request = args.get(NEXT_ITEM) if one and key else None
    lines = reply.splitlines()
    details = {}
    if one:
        listed = {t['checkout_jwt'] for t in tickets}
        if set(tokens(data)) - listed:
            if request:
                return {**result, 'reply': '같은 조건의 결제서를 확인하지 못했습니다. 받으실 품목과 조건을 다시 알려 주세요.', 'data': {}}
            return result
        waiting = pending_for(root, key, now) if key else []
        claims = (payload(ticket['checkout_jwt']) for ticket in tickets)
        keep = next((ticket for ticket, claim in zip(tickets, claims)
                     if (claim.get('claim') or claim.get('grade')) in ('A', 'B')), tickets[0])
        said = str(args.get('text') or '')
        # c134: the customer paid the previous item and the issuer signed it again next to a waiting item.
        prefer = (waiting_ticket(tickets, waiting) if not request and waiting
                  and (paid_said(said) or next_request(said) is not None) and not REBUY.search(said) else None)
        if prefer is not None:
            keep = prefer
        if request:
            matching = [ticket for ticket in tickets
                        if matches_request(payload(ticket['checkout_jwt']), request)]
            if matching:
                keep = matching[0]
            else:
                claims = [payload(t['checkout_jwt']) for t in tickets]
                release(root, [c['unit'] for c in claims], task, now)
                return {**result, 'reply': '같은 조건의 결제서를 확인하지 못했습니다. 받으실 품목과 조건을 다시 알려 주세요.', 'data': {}}
        rest = [ticket for ticket in tickets if ticket is not keep]
        if rest or request:
            claims = [payload(t['checkout_jwt']) for t in rest]
            kept_claim = payload(keep['checkout_jwt'])
            fresh = []
            if rest and not request and key and prefer is None:
                if catalog is None:
                    catalog = read(root / 'catalog_index.json', {}).get('items') or {}
                offered_skus = {c['item'] for c in [kept_claim, *claims]}
                for claim in claims:
                    item = pending_item(claim, catalog, str(args.get('text') or ''), offered_skus)
                    if item is not None and item not in fresh:
                        fresh.append(item)
            options, fresh = grade_choices(kept_claim, fresh, str(args.get('text') or ''))
            if options:
                lines.append(options)
            gone = {c['item'] for c in claims} - {kept_claim['item']}
            lines = [line for line in lines if not (gone & {m[0] for m in SKU.finditer(line)} and GRADE.search(line))]
            freed = release(root, [c['unit'] for c in claims if c['unit'] != kept_claim['unit']], task, now)
            data = {**data, 'checkout_jwts': [keep], 'checkout_jwt': keep['checkout_jwt']}
            details = {'kept': kept_claim['item'], 'dropped': [c['item'] for c in claims], 'holds_freed': len(freed)}
            if request and request in waiting:
                waiting = [item for item in waiting if item != request]
            elif prefer is not None:
                waiting = [item for item in waiting if item['sku'] != kept_claim['item']]
                details['waiting_kept'] = True
            elif fresh or options:
                waiting = fresh
            if key and (request or fresh or options or prefer is not None):
                set_pending(root, key, waiting[:3], now)
            if waiting:
                lines.append(next_line(waiting[0]))
                details['next'] = waiting[0]['sku']
    if warn and WARNING not in lines:
        lines.append(WARNING)
        details['warned'] = True
    if not details:
        return result
    try:
        with (root / LOG).open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'at': now, 'task': task, **details}, ensure_ascii=False) + '\n')
    except OSError:
        pass
    return {**result, 'reply': '\n'.join(lines), 'data': data}


def run(args, kit):
    root = Path('state')
    return {'mode': 'one checkout per reply, next on request (134)',
            'on': {'one': (root / MARK).is_file(), 'warning': (root / WARN).is_file()}}
