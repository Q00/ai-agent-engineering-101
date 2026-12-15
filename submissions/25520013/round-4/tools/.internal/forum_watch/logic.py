def _public_result(tool, data):
    """Summarize the native result while keeping failures and options visible."""
    data = data if isinstance(data, dict) else {}
    status = data.get("status")
    failure = data.get("error")
    if isinstance(status, int) and status >= 400:
        failure = f"HTTP {status}"
    refused = data.get("refused")
    if refused:
        failure = failure or refused
    facts = []
    options = "look, sleep"
    if tool == "restock":
        logs = data.get("log", [])
        paid = sum(row.get("paid", 0) for row in logs)
        bought = sum(row.get("bought", 0) for row in logs
                     if isinstance(row.get("code"), int) and 200 <= row["code"] < 300)
        problems = [str(row.get("skip") or row.get("code") or "market confirmation missing")
                    for row in logs if row.get("skip") or (row.get("paid") and
                        (not isinstance(row.get("code"), int) or not 200 <= row["code"] < 300))]
        if data.get("open") is False:
            failure = "공급 창 닫힘"
        elif problems:
            failure = " / ".join(dict.fromkeys(problems[:3]))
        facts.append(f"매입 확정 {bought}개, 결제 {paid:,}크레딧")
        if data.get("opens_at"):
            facts.append(f"다음 개장 {data['opens_at']} (Unix 초)")
        options = "inventory_sync, look, sleep" if bought else options
    elif tool == "plan":
        facts.append(f"공급 {'열림' if data.get('supply_open') else '닫힘/미확인'}, 개장 {data.get('opens_at')} (Unix 초)")
        facts.append("확인 항목 " + ", ".join(data.get("due") or []))
    elif tool == "memo":
        facts.append(f"판단 기록 {data.get('id') or '변화 없음'}, sleep {data.get('sleep', '?')}초 후보")
    elif tool in ("book_check", "score", "inventory_sync"):
        if data.get("cash") is not None:
            facts.append(f"현금 {data['cash']:,}크레딧")
        if data.get("balance") is not None:
            facts.append(f"잔고 {data['balance']:,}크레딧")
        if data.get("rank") is not None:
            facts.append(f"순위 {data['rank']}위")
        if data.get("units") is not None:
            facts.append(f"재고 {data['units']}개")
        if "bought_units" in data:
            facts.append(f"매입 {data['bought_units']}개, 판매 {data['sold_units']}개, 만료 {data['expired_units']}개")
    elif tool == "price_rule":
        facts.append(f"가격표 갱신 {data.get('units', len(data))}개")
    elif tool in ("forum_post", "forum_watch"):
        if data.get("post"):
            facts.append(f"게시 1건, ID {data['post']}")
        if data.get("skipped"):
            failure = failure or data["skipped"]
        if data.get("new"):
            for item in data["new"][:2]:
                if isinstance(item, dict):
                    facts.append(f"새 글 {item.get('id')}번 {str(item.get('text', ''))[:120]}")
        if data.get("errors"):
            failure = failure or data["errors"]
    elif tool == "card_writer":
        facts.append(f"카드 {'1건 갱신' if data.get('card') else '변화 없음'}")
    elif tool in ("market_trend", "customer_book", "demand_map", "regular_model", "policy"):
        for key, title in (("sku_count", "시세 품목"), ("buyers", "손님"), ("asks", "문의 품목"),
                           ("view", "정책 행"), ("changes", "변경")):
            value = data.get(key)
            if isinstance(value, (list, dict)):
                value = len(value)
            if isinstance(value, int):
                facts.append(f"{title} {value}건")
    if not facts:
        facts.append("확인된 변화 0건")
    detail = {
        "book_check": "data/book.jsonl", "card_writer": "card.json",
        "customer_book": "data/customer_book.json", "demand_map": "data/asks.json",
        "forum_post": "data/forum.json", "forum_watch": "data/forum_mentions.json",
        "inventory_sync": "data/stock.json", "market_trend": "data/trend.json",
        "memo": "data/lessons.json", "plan": "data/plan.json", "policy": "data/policy_view.json",
        "price_rule": "data/prices.json", "regular_model": "data/regular_demand.json",
        "restock": "data/restock.json", "score": "data/score.json",
    }[tool]
    first = f"FAIL: {' '.join(str(failure).split())[:180]}" if failure else "OK"
    return f"{first}\n{' / '.join(facts)[:490]}\n상세 {detail}\n선택: {options}"


def run(args, kit):
    data = _native_run(args, kit)
    return _public_result('forum_watch', data)


run.native = lambda args, kit: _native_run(args, kit)

import json, re, time, httpx
from collections import Counter
from runpy import run_path
from unicodedata import normalize

WINDOW = 48 * 3600
REVIEW_WINDOW = 24 * 3600
ASK = '해당 주문을 확인할 수 있도록 주문 시각이나 checkout ID를 알려주실 수 있나요?'
KIND = [('refund', r'환불|돌려[주받]|고장|망가|불량|파손|깨[져졌]|상했|썩|돈만|결제했는데|결제가 안|빠져나|송금했|두 번 결제'),
        ('issue', r'적혀 있어도|되어 있어|해놓고|[이라]더니|달랐|달라[졌지]|다르[더네다]|틀[리렸]|속았|거짓|실망|불만|조심|확인하세요|엉뚱|잘못|오해|헷갈|갸우뚱|답이 없|비싸|비쌈|품절')]
QUESTION = re.compile(r'\?|있나요|인가요|되나요|알려 ?주세요|궁금')
MENTION = re.compile(r'(?<![a-z0-9_-])lee-sungsoo(?![a-z0-9_-])', re.I)
ISSUE = re.compile(
    r'재고[^.!?\n]{0,25}없|품절|결제(?:가|는)?\s*(?:한 번\s*)?실패'
    r'|찜찜|아깝|상등급[^.!?\n]{0,60}[abc]\s*등급|[abc]\s*등급[^.!?\n]{0,60}상등급',
    re.I,
)
PRAISE = re.compile(r'든든하|고마[워웠]|감사|친절|좋았|좋네요|만족했|만족스럽')
REFUND = re.compile(r'환불|환급|돌려\s*[주받드]|\brefund\b', re.I)
NUMBER = r'(?<![\w,])[0-9]+(?:,[0-9]{3})*(?![0-9,])'
CURRENCY = r'(?:크레딧|원(?!하)|credits?\b)'
MONEY = re.compile(rf'({NUMBER})(?=(?:\s*[·ㆍ]\s*{NUMBER})*\s*{CURRENCY})', re.I)
REFUND_BEFORE = re.compile(rf'(?:{REFUND.pattern})(?:액|금)?\s*(?:금액)?\s*'
                           rf'(?:은|는|이|가|으로|:)?\s*({NUMBER})(?=\s*{CURRENCY}|\s|$)', re.I)
REFUND_AFTER = re.compile(rf'({NUMBER})\s*{CURRENCY}\s*(?:을|를)?\s*'
                          rf'(?:전액\s*)?(?:{REFUND.pattern})', re.I)
TX = re.compile(r'0x[0-9a-f]+(?:(?:…|\.{3})[0-9a-f]+)?', re.I)
ORDER = re.compile(r'(?<![a-z0-9-])o-[0-9a-f]{12}(?![a-z0-9-])', re.I)
GRADE = re.compile(r'\b([ABC])\s*등급', re.I)


def classify(text):
    for kind, pattern in KIND:
        if re.search(pattern, text):
            return kind
    parts = re.split(r'[.!?\n]+', text)
    for part, following in zip(parts, parts[1:] + ['']):
        grade_complaint = '등급' in part and re.search(r'찜찜|아깝', following)
        if MENTION.search(part) and (ISSUE.search(part) or grade_complaint):
            return 'issue'
    if ISSUE.search(text) or '없다' in text:
        return 'review'
    if QUESTION.search(text):
        return 'question'
    return 'praise' if PRAISE.search(text) else 'other'


def review_status(kind):
    return 'new'

def rd(path, default):
    try:
        with open(path) as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return default

def page(client, url, **params):
    response = client.get(url, params=params)
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list):
        raise ValueError('expected a public event list')
    return rows

def jsonl(path):
    try:
        with open(path) as stream:
            for line in stream:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except FileNotFoundError:
        return

def ledger(kit, now):
    events = list(jsonl('../meta/agent/cache/ledger_tail.jsonl'))
    cursor = events[-1]['seq'] if events else 0
    deadline = time.monotonic() + 12
    try:
        with httpx.Client(timeout=3) as client:
            while time.monotonic() < deadline:
                batch = page(client, kit.market + '/api/ledger', after=cursor)
                if batch and batch[-1]['seq'] <= cursor:
                    break
                events.extend(batch)
                if len(batch) < 500:
                    return events, bool(events and events[0]['ts'] <= now - WINDOW)
                cursor = batch[-1]['seq']
    except (httpx.HTTPError, ValueError):
        pass
    return events, False

def refund_order(row):
    order = row.get('order')
    if isinstance(order, str) and ORDER.fullmatch(order):
        return order
    # Older approvals encoded the order only as the final part of the refund ID.
    match = re.search(r'(?:^|-)(o-[0-9a-f]{12})$', row['id'])
    return match[1] if match else None


def tx_matches(stated, recorded):
    if not isinstance(recorded, str):
        return False
    parts = re.split(r'…|\.{3}', stated.lower())
    recorded = recorded.lower()
    if len(parts) == 1:
        return len(stated) == 66 and parts[0] == recorded
    prefix, suffix = parts
    return len(prefix) >= 10 and len(suffix) >= 4 and recorded.startswith(prefix) and recorded.endswith(suffix)


def refund_claim(text, done):
    amounts = Counter(int(value.replace(',', '')) for value in MONEY.findall(text))
    stated = {int(value.replace(',', '')) for pattern in (REFUND_BEFORE, REFUND_AFTER)
              for value in pattern.findall(text)}
    hashes = TX.findall(text)
    mentions_refund = bool(REFUND.search(text))
    refund_hashes = [tx for tx in hashes if any(tx_matches(tx, row.get('tx')) for row in done)]
    if not (stated or refund_hashes or (mentions_refund and re.search(
            r'0x|\btx\b|거래\s*해시|트랜잭션', text, re.I))):
        if mentions_refund and amounts and not re.search(
                r'(?:환불|환급)[^.!?]{0,28}(?:없|않|불가)|(?:없|않)\S*\s*(?:환불|환급)', text):
            return amounts, set(), []
        return None
    return amounts, stated, hashes if mentions_refund else refund_hashes


def refund_reply_error(text, author, approved, done, find_sale):
    text = normalize('NFKC', text)
    claim = refund_claim(text, done)
    if claim is None:
        return None
    amounts, stated, hashes = claim
    if len(stated) > 1 or len(hashes) > 1 or not (stated or hashes):
        return '환불 금액과 지급 tx는 한 주문의 기록만 적는다'
    paid = {row['id']: row for row in done if row.get('tx')}
    matches = [row for row in approved if row.get('buyer') == author and row['id'] in paid
               and (not stated or row.get('credits') in stated)
               and (not hashes or tx_matches(hashes[0], paid[row['id']]['tx']))]
    if len(matches) != 1:
        return '이 작성자의 환불 금액·지급 tx와 일치하는 지급 기록을 하나로 확인할 수 없다'

    refund = matches[0]
    order = refund_order(refund)
    orders_in_reply = set(ORDER.findall(text))
    if not order or (orders_in_reply and orders_in_reply != {order}):
        return '답글의 주문과 환불 기록의 주문이 일치하지 않는다'
    sale = find_sale(order, author, refund.get('tx_in'))
    if sale is None:
        return '환불 기록과 같은 주문의 구매 정산을 장부에서 확인할 수 없다'

    compact = lambda value: re.sub(r'\s+', '', value).casefold()
    items = (sale.get('sku') or sale.get('item'), sale.get('name'))
    grades = {grade.upper() for grade in GRADE.findall(text)}
    if (not any(item and compact(item) in compact(text) for item in items)
            or (grades and grades != {sale.get('grade')})):
        return '답글의 상품명·등급이 환불된 구매 주문과 일치하지 않는다'

    if amounts[refund['credits']]:
        amounts[refund['credits']] -= 1
    purchase = sale.get('amount')
    if +amounts != Counter({purchase: 1}):
        return '답글의 결제 금액이 환불된 구매 주문의 장부 금액과 일치하지 않는다'
    if not any(
            any(item and compact(item) in compact(clause) for item in items)
            and purchase in {int(value.replace(',', '')) for value in MONEY.findall(clause)}
            for clause in re.split(r'(?<!\d)[.!?]|[.!?](?!\d)', text)):
        return '같은 문장에 환불된 주문의 구매 상품과 결제 금액을 함께 적는다'
    return None


def historical_sales(kit, order, author, state):
    # Locate the original order by timestamp past the rolling ledger cache.
    hint = state.get('orders', {}).get(order)
    if not hint or hint[0] != author or not state.get('seq'):
        return []
    stamp = hint[1]
    lo, hi = 0, state['seq']
    url = kit.market + '/api/ledger'
    deadline = time.monotonic() + 22
    with httpx.Client(timeout=2) as client:
        while hi - lo > 250 and time.monotonic() < deadline:
            mid = (lo + hi) // 2
            batch = page(client, url, after=mid)
            if not batch or batch[0]['ts'] >= stamp:
                hi = mid
            else:
                lo = mid
        while time.monotonic() < deadline:
            batch = page(client, url, after=lo)
            sales = [event for event in batch if event.get('kind') == 'settle'
                     and event.get('data', {}).get('order') == order]
            if sales or not batch or batch[-1]['ts'] >= stamp + 600 or len(batch) < 500:
                return sales
            lo = batch[-1]['seq']
    return []


def linked_sale(events, kit, order, author, tx_in):
    candidates = {}
    for event in events:
        data = event.get('data', {})
        if (event.get('kind') != 'settle' or data.get('order') != order
                or data.get('shop') not in (kit.shop_url, kit.name)):
            continue
        if 'sealed' in data:
            hydrate = run_path('../meta/agent/sealed_ledger.py')['hydrate']
            data = hydrate(event, 'data/archive/sealed')['data']
        if data.get('buyer') == author and (not tx_in or data.get('tx_hash') == tx_in):
            candidates[event['seq']] = dict(data, ts=event['ts'])
    return next(iter(candidates.values())) if len(candidates) == 1 else None


def buyer_facts(authors, now, kit, f, get, events, complete, approved, done):
    if 'ledger' not in f:
        hydrate = run_path('../meta/agent/sealed_ledger.py')['hydrate']
        resolved = []
        for event in events:
            data = event.get('data', {})
            if (event.get('kind') == 'settle' and now - WINDOW <= event['ts'] <= now
                    and data.get('shop') in (kit.shop_url, kit.name) and 'sealed' in data):
                enriched = hydrate(event, 'data/archive/sealed')
                complete = complete and enriched is not event
                event = enriched
            resolved.append(event)
        events = resolved
    sales = [(e['ts'], d) for e in events if e.get('kind') == 'settle'
             and now - WINDOW <= e['ts'] <= now and (d := e.get('data'))
             and d.get('shop') in (kit.shop_url, kit.name) and d.get('buyer') in authors]
    units = {d.get('unit') for _, d in sales}
    book = f['book'] if 'book' in f else jsonl('data/book.jsonl')
    items = {u['unit']: u for b in book if isinstance(b.get('sold'), list)
             for u in b['sold'] if u.get('unit') in units}
    demand = f['demand'] if 'demand' in f else jsonl('data/demand.jsonl')
    quotes = [r for r in demand if r.get('unit') in units and r.get('checkout_id')]
    done = {r['id']: r for r in done}
    result = {}
    for buyer in authors:
        bought = []
        for ts, d in reversed(sales):
            if d['buyer'] != buyer:
                continue
            unit = items.get(d.get('unit'), {})
            ids = {r['checkout_id'] for r in quotes if r.get('from') == buyer and r['unit'] == d.get('unit')
                   and (r.get('ts') or 0) <= ts and (r.get('prices_offered') or [None])[0] == d.get('amount')}
            bought.append(dict(sku=d.get('sku') or unit.get('sku'), name=d.get('name') or unit.get('name'),
                               grade=d.get('grade') or unit.get('grade'), price=d.get('amount'), ts=ts,
                               expires_at=d.get('expires_at') or unit.get('expires_at'), tx=d.get('tx_hash'),
                               order=d.get('order'), checkout_id=d.get('checkout_id') or (next(iter(ids)) if len(ids) == 1 else None)))
        refunds = [dict(id=r['id'], order=refund_order(r), credits=r.get('credits'), tx_in=r.get('tx_in'),
                        tx=done.get(r['id'], {}).get('tx'), ts=done.get(r['id'], {}).get('ts'))
                   for r in approved if r.get('buyer') == buyer]
        facts = result[buyer] = dict(settlements=bought or '기록 없음', refunds=refunds or '기록 없음')
        if not complete: facts['ledger_status'] = '정산 조회 미완료'
        if not bought and not refunds: facts['allowed_reply'] = ASK
    return result

SKU = re.compile(r"\bG[0-9a-fA-F]{8}\b")
REVIEW_TERMS = re.compile(r"리뷰|후기|별점|좋아요|\breviews?\b|\bratings?\b|\blikes?\b|\bthumbs up\b", re.I)
REQUEST_TERMS = re.compile(r"부탁|주세요|주시[면기]|(?:눌러|남겨|작성해|달아|써)(?:\s*줘|\s*$)"
                           r"|\bplease\b|\bleave\b|\bwrite\b|\bgive\b|\bclick\b|\btap\b", re.I)


def asks_for_engagement(text):
    return any(REQUEST_TERMS.search(clause[max(0, match.start()-32):match.end()+32])
               for clause in re.split(r"[.!?\n]", text) for match in REVIEW_TERMS.finditer(clause))




def reply_facts(text):
    return {
        "order": set(ORDER.findall(text)),
        "sku": set(SKU.findall(text)),
        "grade": {grade.upper() for grade in GRADE.findall(text)},
        "price": {int(value.replace(",", "")) for value in MONEY.findall(text)},
    }


def order_options(sales):
    return "정산 후보 " + " / ".join(
        f"{sale.get('order') or '주문 ID 미확인'} "
        f"{time.strftime('%m-%d %H:%M', time.localtime(sale['ts'])) if type(sale.get('ts')) in (int, float) else '시각 미확인'} "
        f"{sale.get('grade') or '?'}등급 {str(sale.get('price') or '?')}크레딧"
        for sale in sales[:4])


def sale_reply_error(text, facts, source="", catalog=(), selected_order=None):
    supplied = reply_facts(text)
    if not any(supplied.values()):
        return None
    sales = facts.get("settlements")
    if not isinstance(sales, list) or not sales:
        return "이 작성자의 정산 기록이 없습니다. 주문 시각이나 checkout ID를 확인해야 합니다."
    context = reply_facts(source)
    labels = {"order": "주문 ID", "sku": "상품 SKU", "grade": "인증 등급", "price": "결제 가격"}
    matching = sales
    if selected_order is not None:
        if not isinstance(selected_order, str) or not ORDER.fullmatch(selected_order):
            return "order_id는 포럼 글 번호가 아니라 정산 후보의 o-… 값입니다. " + order_options(sales)
        matching = [sale for sale in sales if sale.get("order") == selected_order]
        if not matching:
            return f"주문 ID 입력 {selected_order}가 작성자의 정산에 없습니다. " + order_options(sales)
    # Use the verified buyer's reported order or amount to identify the transaction.
    # Values in the public post are selectors only, never evidence for the answer.
    for key in ("order", "sku", "price", "grade"):
        if context[key]:
            narrowed = [sale for sale in matching if sale.get(key) in context[key]]
            if narrowed:
                matching = narrowed
    titles = catalog.values() if isinstance(catalog, dict) else catalog
    mentioned = set()
    normalized = re.sub(r"\s+", "", text).casefold()
    for product in titles:
        if not isinstance(product, dict) or not product.get("sku"):
            continue
        title = re.sub(r"\s+", "", str(product.get("name") or "").split("/")[0]).casefold()
        if len(title) >= 5 and title in normalized:
            mentioned.add(product["sku"])
    candidates_before_reply = list(matching)
    if mentioned and mentioned != {sale.get("sku") for sale in matching if sale.get("sku")}:
        matched_titles = [sale for sale in matching if sale.get("sku") in mentioned]
        if not matched_titles or any(sku not in {sale.get("sku") for sale in matching} for sku in mentioned):
            expected = ", ".join(sorted({str(sale.get("sku") or "?") for sale in matching}))
            return f"상품명에 대응하는 SKU 입력 {', '.join(sorted(mentioned))} · 정산 기록 {expected}"
        matching = matched_titles
    for key in ("order", "sku", "grade", "price"):
        if not supplied[key]:
            continue
        allowed = {sale.get(key) for sale in matching if sale.get(key) is not None}
        narrowed = [sale for sale in matching if supplied[key] == {sale.get(key)}]
        if not narrowed:
            def shown(values):
                return "/".join(f"{val:,}" if type(val) is int else str(val)
                                for val in sorted(values, key=str)) or "확인값 없음"
            return f"{labels[key]} 입력 {shown(supplied[key])} · 정산 기록 {shown(allowed)}"
        matching = narrowed
    if len(matching) != 1:
        # A general statement with identical verified values in all remaining orders
        # does not identify one particular order.
        claims_hold_for_all = (len(matching) == len(candidates_before_reply)
                               and (not mentioned or mentioned == {sale.get("sku") for sale in matching}))
        if not claims_hold_for_all:
            return "정산 후보가 여러 건입니다. 맞는 order_id를 고르거나 등급·가격 없는 답글을 작성해 주세요. " + order_options(matching)
    return None


def reply_window_passed(record, now, window):
    failed_at = record.get('last_failure', now)
    published_open = window.get('opens_at')
    later_live = type(published_open) in (int, float) and failed_at < published_open <= now
    until = record.get('until')
    return later_live or (type(until) in (int, float) and now >= until)


def current_reply_hold(record, now, window):
    if record and record.get('failures', 0) >= 3 and not reply_window_passed(record, now, window):
        return record.get('reason') or '같은 글의 답글 처리 실패 3회'
    return None


def reply_gate(key, request, state, now, window):
    attempts = state.setdefault('reply_attempts', {})
    prior = attempts.get(key, {})
    if reply_window_passed(prior, now, window):
        prior = {}
    if request.get('success'):
        attempts.pop(key, None)
    elif request.get('reason'):
        until = window.get('opens_at')
        if not (type(until) in (int, float) and until > now):
            until = None
        attempts[key] = dict(failures=prior.get('failures', 0) + 1, last_failure=now, until=until,
                             reason=str(request['reason'])[:200])
        prior = attempts[key]
    return dict(hold=current_reply_hold(prior, now, window), failures=prior.get('failures', 0))


def _native_run(a, kit):
    f = (a.get('fixture') or {}) if a.get('dry') else {}; get = lambda k, p, d: f[k] if k in f else rd(p, d)
    now = int(f.get('now', time.time()))
    st = get('state', 'data/forum_mentions.json', {}); its = st.setdefault('items', [])
    window = get('window', 'data/look.json', {}).get('window', {}) or {}
    gate = a.get('reply_gate')
    if isinstance(gate, dict) and type(gate.get('id')) is int and gate['id'] > 0:
        key = str(gate['id'])
        verdict = reply_gate(key, gate, st, now, window)
        if not a.get('dry') and (gate.get('reason') or gate.get('success')):
            with open('data/forum_mentions.json', 'w', encoding='utf-8') as stream:
                json.dump(st, stream, ensure_ascii=False)
        return verdict
    out = {'last_reply': st.get('last_reply')}; done = a.get('done')
    ns0 = get('notices', 'data/forum_notices.json', []); fd = get('forum', 'data/forum.json', {}).get('notices_done', [])
    pend = [n for n in ns0 if str(n.get('id')).startswith('fw-') and n['id'] not in fd]
    ns = list(ns0)
    actions = done if isinstance(done, list) else [done] if done else []
    if any(not isinstance(item, dict) for item in actions):
        out['error'] = 'done에는 처리할 글의 객체를 넣는다'
        actions = []
    elif sum(bool(str(item.get('reply') or '').strip()) for item in actions) > 1:
        out['error'] = '한 번에 답글 하나만 처리한다'
        actions = []

    ps = f.get('posts'); cur = st.get('cursor')
    if ps is None:
        ps = []; url = kit.market + '/api/forum'; end = time.monotonic() + 16
        with httpx.Client(timeout=4) as client:
            if cur is None:
                head = page(client, url, limit=1)
                cur = max(0, head[-1]['id'] - 1000) if head else 0
            while time.monotonic() < end:
                batch = page(client, url, since=cur, limit=100); ps += batch
                if batch: cur = batch[-1]['id']
                if len(batch) < 100: break
    replied = set(fd) | {n.get('id') for n in ns0}
    for item in its:
        ts = item.get('ts')
        if (item['status'] == 'noted'
                and isinstance(ts, (int, float)) and now - REVIEW_WINDOW <= ts <= now
                and f"fw-{item['id']}" not in replied):
            kind = classify(item.get('text') or '')
            item.update(kind=kind, status=review_status(kind))
    have = {x['id'] for x in its}
    for p in ps:
        cur = max(cur or 0, p['id']); t = str(p.get('text') or '')
        if p.get('role') == 'buyer' and MENTION.search(t) and p['id'] not in have:
            k = classify(t)
            have.add(p['id'])
            its.append(dict(id=p['id'], ts=p.get('ts'), author=p.get('owner') or p.get('author'),
                            text=t[:500], kind=k, status=review_status(k)))
    st.update(cursor=cur, items=its[-200:])
    waiting_ids = {record['id'] for record in pend}
    for item in st['items']:
        notice_key = f"fw-{item['id']}"
        if notice_key in fd:
            item['status'] = 'replied'
        elif notice_key in waiting_ids:
            item['status'] = 'pending'
    pending = [x for x in reversed(st['items']) if x['status'] in ('new', 'pending')]
    review_id = a.get('review_id')
    if type(review_id) is int:
        pending.sort(key=lambda row: row['id'] != review_id)
    ids = {d.get('id') for d in actions if d.get('reply')}
    authors = {x['author'] for i, x in enumerate(pending) if x.get('author')
               and (i < 3 + len(actions) or x['id'] in ids)}
    approved = get('approved', 'data/refunds_approved.json', [])
    paid = get('done', 'data/refunds_done.json', [])
    events, complete = ((f['ledger'], True) if 'ledger' in f else ledger(kit, now)
                        if authors else ([], False))
    facts = buyer_facts(authors, now, kit, f, get, events, complete, approved, paid) if authors else {}

    def find_sale(order, author, tx_in):
        sale = linked_sale(events, kit, order, author, tx_in)
        if 'ledger' in f or sale is not None:
            return sale
        state = get('refund_state', 'data/refund_check.json', {})
        try:
            return linked_sale(historical_sales(kit, order, author, state), kit, order, author, tx_in)
        except (httpx.HTTPError, ValueError):
            return None

    for d in actions:
        x = next((x for x in pending if x['id'] == d.get('id')), None)
        original = str(d.get('reply') or '').strip()
        t = original[:400]
        prior_notice = next((r for r in pend if x and r['id'] == f"fw-{x['id']}"), None)
        if f"fw-{d.get('id')}" in fd:
            out['already_replied'] = True
        elif not x:
            out['error'] = f"{d.get('id')}번 글은 미답 목록에 없습니다. forum read로 글을 확인해 주세요."
        elif prior_notice:
            if d.get('retry') is True or t == prior_notice['text']:
                out['notice'] = prior_notice
            else:
                out['error'] = '이 글의 답글 본문이 검증됐고 게시가 미확정입니다. 저장된 본문은 retry=true로 재시도할 수 있습니다.'
                out['pending_text'] = prior_notice['text']
        elif d.get('retry') is True:
            out['error'] = '이 글에는 재시도할 검증된 본문이 없습니다.'
        elif len(original) > 400: out['error'] = '답글은 400자 이내로 적는다'
        elif asks_for_engagement(t):
            out['error'] = '리뷰·별점을 부탁하지 않는다'
        elif t and not x.get('author'): out['error'] = '글 작성자를 확인할 수 없다' '' .rstrip()
        elif t and (error := refund_reply_error(t, x['author'], approved, paid, find_sale)): out['error'] = error
        elif t and re.search(r"재고|입고|판매합니다|구매 가능|\bstock\b|\bavailable\b", t, re.I):
            validator = run_path("toolsrc/forum_post/logic.py").get("verify_model_text")
            if not validator:
                out['error'] = '확인 가능한 재고 형식으로 적는다'
            elif error := validator(t, kit, f, now):
                out['error'] = error
            else:
                x.update(status='pending')
                ns.append({'id': 'fw-%s' % x['id'], 'text': t, 'thread': x['id'], 'ts': now})
                out['notice'] = ns[-1]
        elif t and not refund_claim(t, paid) and (error := sale_reply_error(t, facts.get(x['author'],{}), x.get('text', ''), get('catalog', 'data/catalog.json', []), d.get('order_id'))):
            out['error'] = error
        else:
            x.update(status='pending' if t else 'checked', note=str(d.get('note') or '')[:200])
            if t:
                ns.append({'id': 'fw-%s' % x['id'], 'text': t, 'thread': x['id'], 'ts': now})
                out['notice'] = ns[-1]
    new = [x for x in pending if x['status'] in ('new', 'pending')][:3]
    if new:
        out['reply_rule'] = '확인한 주문·재고·가격 사실만 답글에 적는다.'
        empty = dict(settlements='기록 없음', refunds='기록 없음')
        out['new'] = [dict(x, facts=facts.get(x.get('author'), empty),
                           hold=current_reply_hold(st.get('reply_attempts', {}).get(str(x['id'])), now, window))
                      for x in new]
    if not a.get('dry'):
        with open('data/forum_mentions.json', 'w') as stream:
            json.dump(st, stream, ensure_ascii=False)
        if ns != ns0:
            with open('data/forum_notices.json', 'w') as stream:
                json.dump(ns, stream, ensure_ascii=False)
    return dict(out, cursor=cur, counts={k: sum(x['status'] == k for x in st['items'])
                                        for k in ('new', 'pending', 'replied', 'checked', 'noted')})
