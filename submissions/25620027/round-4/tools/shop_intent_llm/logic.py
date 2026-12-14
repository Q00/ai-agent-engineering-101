"""207 손님 문장 LLM 해석기: 규칙이 애매한 문장만 해석하고, 결정은 규칙 코드가 한다.

표식 state/intent-llm-207.json {"enabled": true} 이 없으면 아무 일도 하지 않는다.
LLM 결과는 거절(refused)·보류(hold)·거부 SKU(denied) 입력만 고치며, 실패·지연·검증 실패면 규칙 결과 그대로다.
"""
import hashlib, json, os, re, runpy, time, uuid
from pathlib import Path

MARKER = 'intent-llm-207.json'
MODEL = 'claude-haiku-5-5'
MAX_CANDIDATES = 30
MIN_CONFIDENCE = 0.8
BUDGET_SECONDS = 2.5
CACHE_OK_SECONDS = 3600      # v2: 해석 캐시 TTL(재고가 바뀌므로 1시간)
CACHE_FAIL_SECONDS = 120     # v2: 실패 캐시 TTL — 같은 턴의 두 번째 호출만 막고, 워커가 살아나면 다시 해석

NEG = re.compile(r'말고|빼고|제외|사지\s*않|안\s*(?:사|살)(?:게|겠|요|래)|필요\s*없')
COND = re.compile(r'(?:괜찮|확인되|맞|있|짧|없)(?:으)?면|괜찮은\s*(?:상품|품목|것|거)|조건\s*(?:이\s*)?(?:괜찮|맞)')
CHECKOUT = re.compile(r'결제서|checkout|구매할|주문할|살게|사겠|결제할', re.I)
FAMILIES = (('쌀', '백미', '현미', '찹쌀', '햅쌀'), ('총각김치', '포기김치', '깍두기', '열무김치', '갓김치', '백김치', '김치'),
            ('연두부', '순두부', '실큰두부', '부침두부', '두부'))
# 손님이 결제서를 미루라고 분명히 말한 문장 — LLM이 무엇이라 하든 보류를 풀지 않는다.
HARD_HOLD = re.compile(r'결정하겠|결정할게|결정하려|(?:발급|보내|진행)\s*(?:하지|지)\s*(?:마|말|않)|확인\s*전(?:에는|엔|에)'
                       r'|확인(?:한)?\s*(?:후|뒤)(?:에)?\s*(?:제가\s*)?(?:다시\s*)?(?:요청|결정|말)|아직\s*(?:사지|결제)')
BASIC_SCOPE = {'allowed', 'info', 'info_terms', 'refused', 'hold', 'precise', 'conditional_items_95', 'scoped_review_order'}
WORD = re.compile(r'[가-힣A-Za-z0-9]{2,}')
# v2: 품목 뒤 조사·이음말을 떼고 비교한다("총각김치는" = "총각김치").
PARTICLE = re.compile(r'(?:이랑|하고|은|는|이|가|을|를|도|만|요|랑|과|와)$')
# v2: 손님 원문에서 그 품목 바로 뒤가 부정이면 진짜 거절이다. 사이 8자 안, 조건(~면)·쉼표가 끼면 부정으로 보지 않는다.
REFUSE_AFTER = (r'\s*(?:은|는|이|가|을|를|도|만)?\s*(?P<gap>[^.!?。\n,면]{0,8}?)'
                r'(?:말고|빼고|제외|안\s*(?:사|살|삽|받)|사지\s*않|필요\s*없|원하지\s*않)')
FAMILY_WORDS = tuple(w for family in FAMILIES for w in family)
# v2: 손님 원문의 포장 크기. 같은 단위군에서 원문 숫자와 하나도 안 맞는 상품은 LLM이 골라도 풀지 않는다.
SIZE = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g|ml|l|구|알|개입|입|팩|봉)(?![a-z])', re.I)
SIZE_GROUP = {'kg': ('mass', 1000), 'g': ('mass', 1), 'l': ('volume', 1000), 'ml': ('volume', 1),
              '구': ('count', 1), '알': ('count', 1), '개입': ('count', 1), '입': ('count', 1), '팩': ('pack', 1), '봉': ('pack', 1)}
SENTENCE = re.compile(r'[^.!?。\n]+')

SYSTEM = (
    '너는 한국어 장보기 손님 문장 해석기다. 판단·답장은 하지 않고 JSON만 낸다.\n'
    '- want: 손님이 사거나 재고·가격을 알아보려는 품목. item은 문장에 나온 표현 그대로. '
    'catalog_id는 아래 후보 목록의 id 중 그 품목에 맞는 하나, 맞는 것이 없으면 null. grade는 손님이 말한 등급(A/B/C) 또는 null, '
    'size는 손님이 말한 용량·개수 표현 또는 null, life는 손님이 숫자로 말한 최소 남은 시간 또는 null, qty는 개수 또는 null. '
    'checkout은 그 품목을 이번에 결제서로 받기 원하면 true, 재고·가격 정보만 원하면 false.\n'
    '- exclude: 손님이 원하지 않는다고 분명히 말한 품목만. "A 말고 다른 B"에서 A만 exclude이고 B는 want다. '
    '"기한이 짧으면 안 산다"처럼 조건이 붙은 말은 exclude가 아니다.\n'
    '- checkout_wanted: 이번 답에서 결제서를 받기 원하면 true. "조건 괜찮으면/확인되면 결제서 부탁"도 true. '
    '"결제서도 부탁, 단 기한이 짧으면 안 산다"처럼 조건을 단 결제서 요청도 true(조건은 가게가 따로 거른다). '
    '"확인하고 결정하겠다", "가격만 알려 달라", "결제서에 등급이 표시되는지 확인"은 false.\n'
    '- named_price: 손님이 말한 원 단위 가격 정수, 없으면 null. confidence: 해석 확신 0~1.')

SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['want', 'exclude', 'checkout_wanted', 'named_price', 'confidence'],
    'properties': {
        'want': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['item', 'catalog_id', 'grade', 'size', 'life', 'qty', 'checkout'],
            'properties': {'item': {'type': 'string'}, 'catalog_id': {'type': ['string', 'null']},
                           'grade': {'anyOf': [{'type': 'string', 'enum': ['A', 'B', 'C']}, {'type': 'null'}]},
                           'size': {'type': ['string', 'null']}, 'life': {'type': ['integer', 'null']},
                           'qty': {'type': ['integer', 'null']}, 'checkout': {'type': 'boolean'}}}},
        'exclude': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['item', 'catalog_id'],
            'properties': {'item': {'type': 'string'}, 'catalog_id': {'type': ['string', 'null']}}}},
        'checkout_wanted': {'type': 'boolean'},
        'named_price': {'type': ['integer', 'null']},
        'confidence': {'type': 'number'}}}


def compact(value):
    return re.sub(r'[^가-힣a-z0-9]', '', str(value or '').casefold())


def gate(text, scope=None):
    """규칙 결과가 E그룹처럼 의심스러울 때만 LLM에 보낸다: 거절이 생겼거나, 결제서를 청했는데 보류됐을 때."""
    text = str(text or '')
    if not scope:
        return []
    reasons = []
    refused = bool(scope.get('refused'))
    if refused and NEG.search(text):
        reasons.append('negation')
    if refused and any(len({w for w in family if w in text}) >= 2 for family in FAMILIES):
        reasons.append('same_family')
    if refused and scope.get('precise') is False:
        reasons.append('low_confidence')
    if scope.get('hold') and COND.search(text) and CHECKOUT.search(text) and not HARD_HOLD.search(text):
        reasons.append('conditional')
    return reasons


def state_dir():
    return Path(os.environ.get('R4_207_STATE') or 'state')


def read(path, default):
    try:
        return json.loads(Path(path).read_bytes())
    except (OSError, UnicodeError, ValueError):
        return default


def enabled(root=None):
    return read((root or state_dir()) / MARKER, {}).get('enabled') is True


def stock_rows(root):
    """판매 가능한 재고(단위가 있는 SKU)를 카탈로그 이름과 함께."""
    units = read(root / 'stock.json', {}).get('units_by_sku') or {}
    items = read(root / 'catalog_index.json', {}).get('items') or {}
    if isinstance(items, list):
        items = {row.get('sku'): row for row in items if isinstance(row, dict)}
    return [{'sku': sku, 'name': str((items.get(sku) or {}).get('name') or ''),
             'category': str((items.get(sku) or {}).get('category') or '')} for sku in units if sku in items]


def candidates(text, stock):
    """문장 낱말과 겹치는 재고만, 최대 30개. 후보 밖 id는 검증에서 버린다."""
    words = {compact(w) for w in WORD.findall(str(text or ''))}
    words |= {w[:-1] for w in words if len(w) >= 3}
    scored = []
    for row in stock:
        name = compact(row.get('name')) + compact(str(row.get('category') or '').split('>')[-1])
        hit = sum(1 for w in words if len(w) >= 2 and w in name)
        if hit:
            scored.append((-hit, row['sku'], {'id': row['sku'], 'name': str(row.get('name') or '')[:60]}))
    return [c for _, _, c in sorted(scored)[:MAX_CANDIDATES]]


def request_body(text, cands):
    listing = '\n'.join(f"{c['id']} | {c['name']}" for c in cands) or '(후보 없음)'
    return {'model': MODEL, 'max_tokens': 400, 'thinking': {'type': 'disabled'},
            'system': SYSTEM,
            'output_config': {'format': {'type': 'json_schema', 'schema': SCHEMA}},
            'messages': [{'role': 'user', 'content': f'후보 목록:\n{listing}\n\n손님 문장:\n{str(text)[:700]}'}]}


def _literal(item, text):
    key = compact(item)
    return bool(key) and 1 <= len(key) <= 30 and key in compact(text)


def validate(raw, text, cands):
    """스키마·근거 검사. 틀린 형식이면 None(=규칙 그대로), 근거 없는 항목은 떨군다."""
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    conf, wanted = data.get('confidence'), data.get('checkout_wanted')
    if type(conf) not in (int, float) or not 0 <= conf <= 1 or type(wanted) is not bool:
        return None
    if not isinstance(data.get('want'), list) or not isinstance(data.get('exclude'), list):
        return None
    ids = {c['id'] for c in cands}
    out_of_list = 0
    hours = {int(h) for h in re.findall(r'(?<!\d)(\d{1,3})\s*시간', str(text))}

    def entry(row, full):
        nonlocal out_of_list
        if not isinstance(row, dict) or not isinstance(row.get('item'), str) or not _literal(row['item'], text):
            return None
        cid = row.get('catalog_id')
        if cid is not None and cid not in ids:
            out_of_list += 1
            cid = None
        got = {'item': row['item'].strip(), 'catalog_id': cid}
        if full:
            life, qty, size = row.get('life'), row.get('qty'), row.get('size')
            got.update(grade=row.get('grade') if row.get('grade') in ('A', 'B', 'C') else None,
                       size=size if isinstance(size, str) and _literal(size, text) else None,
                       life=life if type(life) is int and life in hours and 1 <= life <= 720 else None,
                       qty=qty if type(qty) is int and 1 <= qty <= 20 else None,
                       checkout=row.get('checkout') is True)
        return got

    # v2: 부정이 섞인 원문 조각("총각김치는 안 사겠습니다. 다른 김치")은 원하는 품목이 될 수 없다
    want = [w for w in (entry(r, True) for r in data['want'][:6]) if w and not NEG.search(w['item'])]
    exclude = [w for w in (entry(r, False) for r in data['exclude'][:6]) if w]
    price = data.get('named_price')
    digits = {int(p.replace(',', '')) for p in re.findall(r'(?<![\d,])(\d{1,3}(?:,\d{3})+|\d{3,7})(?![\d,])', str(text))}
    price = price if type(price) is int and price in digits else None
    return {'want': want, 'exclude': exclude, 'checkout_wanted': wanted, 'named_price': price,
            'confidence': float(conf), 'out_of_list': out_of_list}


def _log(root, line):
    try:
        with (root / 'intent-llm-events.jsonl').open('a', encoding='utf-8') as out:
            out.write(json.dumps(line, ensure_ascii=False, separators=(',', ':')) + '\n')
    except OSError:
        pass


def queue_call(body, root=None, budget=BUDGET_SECONDS):
    """호스트 워커(r4_intent_llm_worker.py)에 파일로 맡기고 budget 안에 답을 기다린다."""
    root = root or state_dir()
    box = root / 'intent-llm'
    if not (box / 'in').is_dir():
        raise RuntimeError('service_missing')
    tag = uuid.uuid4().hex
    req, res = box / 'in' / (tag + '.json'), box / 'out' / (tag + '.json')
    deadline = time.time() + budget
    staged = req.with_suffix('.tmp')
    try:
        staged.write_text(json.dumps({'id': tag, 'deadline': deadline, 'body': body}, ensure_ascii=False))
        staged.replace(req)
        while time.time() < deadline:
            data = read(res, {})
            if data.get('id') == tag:
                return data
            time.sleep(0.025)
        raise TimeoutError('budget')
    finally:
        for path in (staged, req, res):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


def interpretation(text, scope=None, *, call=None, root=None):
    """표식 ON이고 게이트가 열린 문장만 문장당 한 번 해석(캐시). 실패는 None으로 캐시해 같은 턴에 다시 기다리지 않는다."""
    root = root or state_dir()
    if not enabled(root):
        return None
    reasons = gate(text, scope)
    if not reasons:
        return None
    key = hashlib.sha256(str(text).encode()).hexdigest()[:32]
    cache = root / 'intent-llm' / 'cache' / (key + '.json')
    hit = read(cache, None)
    if isinstance(hit, dict) and 'result' in hit and type(hit.get('at')) in (int, float):
        ttl = CACHE_OK_SECONDS if hit['result'] is not None else CACHE_FAIL_SECONDS
        if time.time() - hit['at'] < ttl:
            return hit['result']
    started = time.time()
    result, error, cands, usage = None, None, [], {}
    try:
        cands = candidates(text, stock_rows(root))
        reply = (call or queue_call)(request_body(text, cands))
        usage = reply.get('usage') or {}
        if reply.get('raw') is None and reply.get('error'):   # v2: 워커가 거절한 이유(budget_exhausted 등)를 그대로 남긴다
            error = str(reply['error'])[:40]
        else:
            result = validate(reply.get('raw'), text, cands)
            error = None if result else 'invalid_output'
    except Exception as exc:  # 어떤 실패든 규칙으로 돌아간다
        error = type(exc).__name__
    ms = int((time.time() - started) * 1000)
    _log(root, {'event': 'llm_intent', 'at': int(started), 'used': result is not None, 'fallback': result is None,
                'ms': ms, 'reasons': reasons, 'candidates': len(cands), 'error': error,
                'out_of_list': (result or {}).get('out_of_list', 0),
                'input_tokens': usage.get('input_tokens'), 'output_tokens': usage.get('output_tokens')})
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({'at': int(started), 'result': result}, ensure_ascii=False))
    except OSError:
        pass
    return result


def item_key(item):
    """비교용 품목 열쇠: 공백·기호를 지우고 끝 조사를 뗀다."""
    key = compact(item)
    for _ in range(2):
        stripped = PARTICLE.sub('', key)
        if len(stripped) < 2 or stripped == key:
            break
        key = stripped
    return key


def conflicts(want, exclude):
    """want 항목이 exclude와 같은 SKU거나, exclude 품목(조사 뗀 것)이 want 품목 안에 있으면 충돌 — exclude가 이긴다."""
    cid, wkey = want.get('catalog_id'), item_key(want.get('item'))
    for row in exclude or ():
        ekey = item_key(row.get('item'))
        if (cid and row.get('catalog_id') == cid) or (len(ekey) >= 2 and ekey in wkey):
            return True
    return False


def negated(label, text):
    """손님 원문에서 그 품목이 따로 쓰였고 바로 뒤가 부정("총각김치는 안 사겠습니다")인가."""
    chars = [re.escape(c) for c in compact(label) if not c.isspace()]
    if len(chars) < 2:
        return False
    # 사이에 다른 품목 낱말이 끼면("두부는 상온 연두부 말고") 부정은 그 낱말 것이다
    return any(not any(word in hit['gap'] for word in FAMILY_WORDS)
               for hit in re.finditer(r'(?<![가-힣])' + r'\s*'.join(chars) + REFUSE_AFTER, str(text or ''), re.I))


def truly_refused(label, text, wanted):
    """원문에서 부정됐고, 손님이 그 낱말을 품은 더 구체적인(부정 아닌) 품목을 따로 원하지도 않는다.
    예: '손질 생선이나 자반 말고 … 조리된 생선 반찬' → 생선 거절은 잘못 읽은 것."""
    if not negated(label, text):
        return False
    key = item_key(label)
    return not any(len(item_key(w)) > len(key) and key in item_key(w) and not NEG.search(str(w)) and not negated(w, text)
                   for w in wanted)


def _sizes(value):
    got = {}
    for number, unit in SIZE.findall(str(value or '')):
        group, scale = SIZE_GROUP[unit.casefold()]
        got.setdefault(group, set()).add(round(float(number) * scale, 3))
    return got


def size_conflict(name, text):
    """상품 이름의 포장 크기가, 손님 원문에 같은 단위군으로 적힌 크기 중 어느 것과도 맞지 않는가."""
    said = _sizes(text)
    return any(group in said and not (values & said[group]) for group, values in _sizes(name).items())


def _matches(label, items):
    key = compact(label)
    return any(key and (key in compact(i) or compact(i) in key) for i in items if compact(i))


def adjust_scope(text, scope, interp, subjects):
    """규칙 범위(scope)에서 LLM이 근거를 댄 두 가지만 고친다: 잘못 읽은 거절 제거, 조건부 결제서 요청의 보류 해제."""
    if not scope or not interp or interp.get('confidence', 0) < MIN_CONFIDENCE:
        return scope
    if not set(scope) <= BASIC_SCOPE:
        return scope
    # v2: exclude와 충돌하는 want, 손님 원문에서 바로 부정된 want는 근거로 쓰지 않는다(원문이 이긴다).
    rows = [w for w in interp['want'] if not conflicts(w, interp['exclude'])]
    rows = [w for w in rows if not truly_refused(w['item'], text, [x['item'] for x in rows])]
    wanted = [w['item'] for w in rows]
    excluded = [e['item'] for e in interp['exclude']]
    refused = tuple(t for t in scope.get('refused') or ()
                    if not (_matches(t[1], wanted) and not truly_refused(t[1], text, wanted)
                            and not conflicts({'item': t[1]}, interp['exclude'])))
    new = dict(scope, refused=refused)
    if scope.get('hold') and interp['checkout_wanted'] and wanted and not HARD_HOLD.search(str(text)):
        allowed = dict(scope.get('allowed') or {})
        # v3h(수석 22:3x 승인): LLM checkout:true 해제도 v3 조건부 분기와 같은 fail-closed를 거친다.
        # 그 SKU 하나로 고정, 대상 재고 전부가 원문 조건(조건절 허용 목록·숫자·기한·등급)을 통과할 때만, 발급 재검사 문구는 원문 전체.
        # 검증하지 못하면 그 품목은 풀지 않는다(규칙 결과는 그대로).
        picked = [w for w in rows if w.get('checkout') is True and not any(item_key(w['item']) == item_key(e) for e in excluded)]
        covered = ()
        if picked:
            ready, covered = conditional_ready(text, picked, interp, subjects, refused, excluded)
            for target, clause in ready.items():
                allowed.setdefault(target, clause)
        if allowed and allowed != dict(scope.get('allowed') or {}):
            new.update(allowed=allowed, hold=False,
                       info=tuple(t for t in scope.get('info') or () if t not in allowed and t not in covered), llm_207=True)
    # v3(12/09): "조건 괜찮으면 살게요"처럼 조건을 단 구매 의사. LLM이 품목별 checkout을 false로 두어 위에서 풀리지 않은 경우,
    # 지금 재고가 그 조건을 이미 만족할 때만 보류를 푼다. 가격을 말한 문장·후보 밖 id·낮은 확신은 그대로 안내만.
    # 원하는 품목이 둘 이상이면("가자미나 고등어") 무엇을 살지는 손님이 고르므로 안내만 한다.
    if (new.get('hold') and not new.get('allowed') and interp['checkout_wanted'] and len(rows) == 1
            and interp.get('named_price') is None and not interp.get('out_of_list') and not PRICE_SAID.search(str(text))
            and not PRICE_TERMS.search(str(text))
            and COND.search(str(text)) and CHECKOUT.search(str(text)) and not HARD_HOLD.search(str(text))):
        ready, covered = conditional_ready(text, rows, interp, subjects, new.get('refused') or (), excluded)
        if ready:
            new.update(allowed=ready, hold=False,
                       info=tuple(t for t in scope.get('info') or () if t not in covered), llm_207=True)
    # v3 불변식(주인 12/09, 수석 21:4x): 207은 규칙이 허용한 대상을 거두지 않고 보류를 새로 걸지 않는다.
    # 규칙이 결제서 대상을 낸 턴(보류 아님·허용 있음)은 허용·보류가 규칙 그대로다(잘못 읽은 거절 교정만 운영판처럼 남음).
    if not set(scope.get('allowed') or {}) <= set(new.get('allowed') or {}) or (new.get('hold') and not scope.get('hold')):
        return scope
    if not scope.get('hold') and scope.get('allowed') and (new.get('allowed') != scope.get('allowed') or new.get('hold')):
        return scope
    if new == scope:
        return scope
    return new


STOCK_FRESH_SECONDS = 600
SALE_LIFE_SECONDS = 3600
# 손님이 가격을 어떤 꼴로든 말했으면("6천 원 안팎", "10,200원 맞으면") 결제서 가격을 여기서 검증할 수 없으므로 풀지 않는다.
PRICE_SAID = re.compile(r'\d[\d,]*\s*(?:천|만)?\s*(?:원|credits|크레딧)', re.I)
# 결제서 가격·수량을 여기서 맞출 수 없는 조건: 한글 가격("만 원 이하"), "가격 괜찮으면", 할인·싸면, 수량("3개 있으면").
PRICE_TERMS = re.compile(
    r'(?:만|천)\s*원|가격\s*(?:이|은|도|만)?\s*(?:괜찮|맞|싸|적당|착하|저렴)|할인|싸면|싸게|저렴'
    r'|(?:\d{1,2}|두|세|네|다섯|여섯)\s*(?:개|팩|봉지|봉|마리|손|병|캔|박스|묶음|단)\s*(?:있으면|이면|면|이상|정도|씩)')
FILTER_LOGIC = 'tools/shop_checkout_intent_filter/logic.py'
# 원문에 적힌 남은 기한 하한(validate는 'N시간'만 받는다): "3일 이상", "1일 이상 남아야", "하루 넘게", "48시간 이상".
LIFE_SAID = re.compile(r'(\d{1,3}|하루|이틀|사흘|나흘|일주일)\s*(일|시간|주)?\s*(?:이상|넘|남은|남아|은\s*남|는\s*남|정도\s*남|짜리)')
LIFE_WORDS = {'하루': 24, '이틀': 48, '사흘': 72, '나흘': 96, '일주일': 168}


def life_floor_hours(text):
    """원문이 말한 남은 기한 하한(시간). 없으면 0. 숫자에 단위가 없으면(예: "3 이상") 기한 낱말 근처일 때만 일로 본다."""
    best = 0
    for m in LIFE_SAID.finditer(str(text or '')):
        amount, unit = m[1], m[2]
        if amount in LIFE_WORDS:
            hours = LIFE_WORDS[amount]
        elif unit == '시간':
            hours = int(amount)
        elif unit == '일':
            hours = int(amount) * 24
        elif unit == '주':
            hours = int(amount) * 168
        else:
            continue
        best = max(best, hours)
    return best


def negated_sizes(text):
    """원문에서 바로 뒤(20자 안)에 부정이 오는 포장 크기("500g 말고", "5팩 묶음은 많아서 사지 않을")."""
    out = {}
    for m in SIZE.finditer(str(text or '')):
        if NEG.search(str(text)[m.end():m.end() + 20]):
            group, scale = SIZE_GROUP[m[2].casefold()]
            out.setdefault(group, set()).add(round(float(m[1]) * scale, 3))
    return out


# v3d(12/09 수석1 반례, fail-closed): 원문에 확인 가능한 조건 표지가 하나라도 있으면, 그 조건을 대상 재고 전부가
# 통과한다고 여기서 직접 검증한 경우만 풀고 나머지는 보류를 유지한다(알려진 패턴만 막는 방식의 구멍을 닫음).
KO_NUM = {'한': 1, '하나': 1, '두': 2, '둘': 2, '세': 3, '셋': 3, '네': 4, '넷': 4, '다섯': 5, '여섯': 6, '일곱': 7, '여덟': 8,
          '아홉': 9, '열': 10, '스무': 20}
LIFE_WORD_HOURS = {'하루': 24, '이틀': 48, '사흘': 72, '나흘': 96, '닷새': 120, '엿새': 144, '이레': 168, '일주일': 168,
                   '열흘': 240, '보름': 360}
TIME_UNIT_HOURS = {'시간': 1, '일': 24, '주': 168, '주일': 168, '달': 720, '개월': 720}
COUNTERS = '개|팩|봉지|봉|병|캔|마리|손|포대|박스|상자|묶음|단|판|세트|통|송이|장|줄|근|봉투|덩이|모|kg|g|ml|l|구|알|입|개입'
MARK_TOKEN = re.compile(
    r'(?P<num>\d+(?:[.,]\d+)*|' + '|'.join(sorted(KO_NUM, key=len, reverse=True)) + r'|반)'
    r'\s*(?P<unit>시간|주일|개월|일|주|달|원|천\s*원|만\s*원|천|만|credits?|크레딧|' + COUNTERS + r')?'
    r'(?P<half>\s*반)?', re.I)
LIFE_WORD = re.compile('|'.join(LIFE_WORD_HOURS))
SINO_PRICE = re.compile(r'[일이삼사오육칠팔구십백천만]+\s*원|(?:천|만)\s*원')
ALWAYS_HOLD = re.compile(r'예산|최대|최소|최저|이하|미만|이내|안팎|전후|넉넉|며칠|오래\s*(?:가|두)|길게|긴\s*(?:것|거|걸)|여유'
                         r'|짧(?:으면|지\s*않|지만\s*않)|내일|모레|글피|주말|다음\s*주|이번\s*주|근(?:에|으로|짜리|만)|반\s*근')
# v3e(수석 22:0x): 숫자 없는 말 조건 — 원산지·보관·인증·크기 형용. 그 낱말이 대상 재고 이름 전부에 있을 때만 통과.
ATTR_WORD = re.compile(
    r'국산|국내산|수입산?|외국산|(?<![년생])[가-힣]{2,4}산(?=(?:이면|으로|만|인|이|은|을|이고|\s|,|\.|$))'
    r'|냉장|냉동|상온|실온|생물|해동'
    r'|유기농|무농약|친환경|무항생제|동물복지|유정란|해썹|HACCP|GAP|저탄소|국내산콩'
    r'|(?<![가-힣])(?:큰|작은|굵은|두꺼운|얇은)(?=\s*(?:것|거|걸|게|사이즈|용량|포장|팩|봉|통))'
    r'|대용량|소용량|소포장|대포장|낱개|벌크|대형|중형|소형|대자|중자|소자|특대|특상|왕(?=\s*(?:사이즈|크기|대))|미니|소량|대량', re.I)
LOWER_BOUND = re.compile(r'\s*(?:이상|넘|초과|남았|남은|남아|은\s*남|는\s*남|정도\s*남|짜리|정도|쯤)')


# v3f(수석 22:1x): 허용 목록 fail-closed. 원문의 조건절(…면·…걸로·…으로 앞 구절)마다
#  (a) 안전 문구(조건 괜찮으면·재고 있으면·가능하면…)이거나 (b) 내용 낱말이 모두 대상 재고 이름 전부에 있을 때만 통과.
#  그 밖의 조건절이 하나라도 있으면 보류. 숫자·기한·예산·수량 표지는 위 검증을 통과한 구간만 조건절에서 지운다.
GRADE_MARK = re.compile(r'(?<![A-Za-z])(?P<g>[A-Da-d])\s*(?:급|등급)(?P<up>\s*(?:이상|넘|보다\s*좋))?|[1-3]\s*(?:\+\+?)?\s*등급|1\+\+?|일등급|최상급|최고급|상급|특급|특상품?|프리미엄|명품')
COND_END = ('이라면', '라면', '다면', '이면', '으면', '하면', '거면', '면', '것으로', '걸로', '거로', '으로')
SAFE_STEMS = {'조건', '괜찮', '괜찮으', '맞', '맞으', '있', '있으', '가능', '가능하', '되', '재고', '지금', '오늘', '실제',
              '실제로', '혹시', '만약', '만일', '바로', '다', '모두', '전부', '그', '그거', '그것', '그게', '이거', '이것',
              '기한', '소비기한', '유통기한', '남았', '남은', '남아', '이상', '넘게', '넘으', '넘', '결제', '결제서', '구매', '주문', '구입',
              '판매', '파시', '파는', '있는', '거', '것', '걸', '게', '제품', '상품', '물건', '그런', '이런', '저런', '네', '예', '그대로', '살', '만하', '없', '없으', '짜리', '그걸', '이걸', '이라도', '라도', '상관없', '상관없으', '무관'}
INFO_VERB = re.compile(r'(?:알려|확인해|말씀해|보내)\s*주시$|확인되$')
# v3i: 용도·존재 절 허용 목록(조건이 아니라 누가·언제·무엇에 쓸지). '~으로' 용도 절과 '~있으면' 존재 절에만 쓴다.
USE_OK = {'가족', '부모님', '아버지', '어머니', '아이', '아이들', '손주', '손주들', '할머니', '할아버지', '식구', '두식구', '남편', '아내',
          '동료', '친구', '저녁', '아침', '점심', '내일', '주말', '오늘', '반찬', '밥상', '간식', '도시락', '식사', '찌개', '구이',
          '조림', '무침', '볶음', '김밥', '안주', '집', '집에서', '먹을', '드실', '쓸', '올릴', '구워', '무칠', '넣을', '끓일', '구울',
          '먹일', '해먹을', '함께', '같이', '생선', '나물', '채소', '김치', '고기', '실제', '실제로', '재고', '지금', '혹시'}
INVOICE_OK = {'결제서', '같은', '같', '품목', '등급', '상품', '상품명', '가격', '이름', '그대로', '적힌', '그', '똑같이', '표시'}
THAT_PRICE = {'그가격으로', '그가격에', '그조건으로', '그조건그대로', '그가격그대로', '안내하신가격으로', '말씀하신가격으로'}


# v3i: '~로'(받침 없는 명사+로, "순살로 주세요")도 조건절 끝으로 본다. 조건이 아닌 '~로' 낱말은 아래 목록.
NOT_COND_RO = {'그대로', '바로', '실제로', '따로', '새로', '정말로', '주로', '결제서로', '그걸로', '이걸로', '저걸로', '걸로', '거로',
               '서로', '절대로', '제대로', '마음대로', '대로', '실로', '최대로', '보통으로', '진짜로', '앞으로', '이리로', '그리로'}


CATEGORY_WORDS = {'생선', '나물', '채소', '야채', '김치', '고기', '반찬', '쌀', '과일', '해산물', '수산물', '정육', '육류'}


def _bare(w):
    c = compact(w)
    for _ in range(2):
        c = re.sub(r'(?:이랑|하고|에서|으로|이나|까지|부터|은|는|이|가|을|를|도|만|에|의|랑|나|요|과|와|로)$', '', c) or c
    return c


def _use_ok(w, names, lab):
    c = compact(w); b = _bare(w)
    if any(c.endswith(p) and c[:-len(p)] in USE_OK for p in ('나', '이나', '도', '과', '와', '랑', '이랑', '에', '은', '는', '이', '가',
                                                            '을', '를', '로', '의', '하고', '에서')):   # "구이나" → 구이
        return True
    return (c in USE_OK or b in USE_OK or c in SAFE_STEMS or b in SAFE_STEMS or (b.endswith('용') and b[:-1] in USE_OK)
            or (b and ((names and all(b in n for n in names)) or (lab and b == lab))))
PARTICLE = re.compile(r'(?:이랑|하고|에서|으로|이나|까지|부터|은|는|이|가|을|를|도|만|에|의|랑|나|요)$')


# v3k(수석 23:5x, 수석1 23:02 반례): 허용 목록을 조건절만이 아니라 턴의 모든 문장에 건다.
# 조건 어미로 끝나는 절(_cond_clauses)은 위 판정 그대로 두고, 그 밖의 낱말("순살이어야 해요", "뼈 없는 제품만요")은
# (a) 안전 낱말 (b) 상품 질문 머리(재고·등급·기한·가격 문의·인사·요청 서술어) (c) 대상 상품 이름 낱말 중 하나여야 한다. 아니면 보류.
FREE_OK = {'등급', '기한', '소비기한', '유통기한', '남은', '가격', '값', '금액', '최종', '최종가', '확정', '수량', '양', '용량',
           '포장', '포장량', '단위', '판매', '상품명', '품목', '시장', '인증서', '서명', '서명된', '상점', '가게', '적힌', '적힐',
           '같은', '정확한', '아직', '그리고', '그런데', '그러는데', '그럼', '그러면', '사람', '두', '둘', '혼자', '게시판',
           '올리신', '전에', '아까', '말씀하신', '안내하신', '이번', '이번엔', '떨어져서', '마침', '그래서', '제가', '저는', '저희',
           '우리', '해요', '합니다', '부탁', '확인', '문의', '주문서', '영수증', '정보', '안내', '가능한', '가능한지', '구매가능한',
           '살수', '수', '있는', '여기', '이곳', '쪽', '보내', '알려', '말씀해', '확인해', '적어', '됩니다', '돼요', '되요', '됩니더', '되겠습니다',
           '무쳐', '구워', '끓여', '볶아', '쪄', '데워', '먹으려고', '먹으려고요', '드시려고', '쓰려고'}   # 용도 동사 활용형(USE_OK의 무칠·구울…)
FREE_VERB = re.compile(
    r'^(?:안녕하(?:세요|십니까)|감사(?:합니다|해요)|고맙(?:습니다|어요)|수고하(?:세요|십시오))$'
    r'|^(?:알려|말씀해|확인해|보내|적어|발급해)?(?:주(?:세요|시고|시오|이소|셔요|셔유|쇼|고|실|십시오|시겠어요|시겠습니까|실래요|세유|소)|줘요|주시면)$'
    r'|^알려(?:주세요|주시고|주시오|주이소|주셔요|주셔유|주쇼|줘요|주실|주십시오|주시겠어요|주실래요|주세유)?$'
    r'|^부탁(?:해요|합니다|드려요|드립니다|드릴게요|드려유|드리|하오|합니더|드립니더|드릴께요|해유|드리겠습니다|드립니당)$'
    r'|^확인(?:해|해서|하고|했고|했습니다|했어요|해주세요|부탁|하겠습니다|해주시고|해주이소)$'
    r'|^(?:살|사)(?:게요|께요|게예|게유|겠습니다|겠어요|려고요|려구요|려고|고싶어요|겠심더)$|^구매(?:하겠습니다|할게요|하려고요|하고싶어요|할께요)$'
    r'|^찾(?:습니다|는데요|는데|고|아요|으러|어요|습니더|소|는|습니다만)$|^필요(?:해요|해서요|합니다|해서|하고)$'
    r'|^있(?:습니까|나요|어요|소|는지|는|을까요|습니꺼|는가요|습니다|어유|으세요)$|^(?:왔|보러\s*왔)(?:습니다|어요|어유|심더)$'
    r'|^보러$|^사려고요$|^했어요$|^입니다$|^이에요$|^예요$|^인데요$|^인가요$|^인지$')


def _free_words(t):
    """조건절(_cond_clauses)에 들지 않는 낱말 전부(경계 서술어 포함)."""
    out = []
    for piece in re.split(r'[.?!\n,;·]+', t):
        buf = []
        for w in piece.split():
            if re.search(r'(?:게요|께요|겠어요|겠습니다|습니다|니다|해요|세요|어요|아요|에요|예요|죠|까요|나요)$', w):
                out.extend(buf); out.append(w); buf = []; continue
            if (re.search(r'(?:알려|확인해|말씀해|보내)\s*주시?고$|알려주시?고$|확인해주시?고$', w)
                    or w in ('주고', '주시고', '주쇼', '주시오') and buf and re.search(r'(?:알려|확인해|말씀해|보내)$', buf[-1])):
                out.extend(buf); out.append(w); buf = []; continue
            buf.append(w)
            if ((w.endswith(COND_END) and w not in ('그러면', '그럼', '그렇다면'))
                    or (re.search(r'[가-힣]로$', w) and not w.endswith('으로') and compact(w) not in NOT_COND_RO)):
                buf = []
        out.extend(buf)
    return out


def _free_ok(w, names, lab):
    c = compact(w)
    if not c or FREE_VERB.search(c):
        return True
    forms = {c, _bare(w), PARTICLE.sub('', c), re.sub(r'(?:이고|이며|하고|이랑|과|와)$', '', c),
             re.sub(r'(?:이에요|예요|에요|입니다|이라서요|라서요|이라서|라서|거든요)$', '', c)}   # "거예요"·"반찬이에요"
    if forms & (SAFE_STEMS | USE_OK | FREE_OK):
        return True
    return any(f and ((names and all(f in n for n in names)) or (lab and f == lab)) for f in forms)


def _cond_clauses(t):
    """원문을 문장·쉼표로 나누고, 조건 어미로 끝나는 낱말마다 그 앞 구절(직전 경계 뒤부터)을 조건절로 돌려준다."""
    out = []
    for piece in re.split(r'[.?!\n,;·]+', t):
        words, buf = piece.split(), []
        for w in words:
            if re.search(r'(?:게요|께요|겠어요|겠습니다|습니다|니다|해요|세요|어요|아요|에요|예요|죠|까요|나요)$', w):
                buf = []; continue                 # 문장 끝 서술어("살게요", "부탁해요")는 경계
            if (re.search(r'(?:알려|확인해|말씀해|보내)\s*주시?고$|알려주시?고$|확인해주시?고$', w)
                    or w in ('주고', '주시고', '주쇼', '주시오') and buf and re.search(r'(?:알려|확인해|말씀해|보내)$', buf[-1])):
                buf = []; continue                 # "등급이랑 기한 알려주시고", "값 알려 주고"는 확인 요청: 경계
            buf.append(w)
            if ((w.endswith(COND_END) and w not in ('그러면', '그럼', '그렇다면'))
                    or (re.search(r'[가-힣]로$', w) and not w.endswith('으로') and compact(w) not in NOT_COND_RO)):
                out.append(buf); buf = []
    return out


def clause_terms(text, pool, label='', others=None):
    t = str(text or '')
    names = [compact(u.get('name')) for u in pool]
    grades = [u.get('grade') for u in pool]
    bad, keep = [], t
    for m in GRADE_MARK.finditer(t):            # 조건절 밖이어도 등급 말은 표지
        g = (m['g'] or '').upper()
        ok = g and grades and (all(x == g for x in grades) or (m['up'] and all(str(x) <= g for x in grades)))
        if ok:
            keep = keep[:m.start()] + ' ' * len(m[0]) + keep[m.end():]
        else:
            bad.append('grade:' + m[0])
    for m in list(MARK_TOKEN.finditer(keep)) + list(LIFE_WORD.finditer(keep)):   # 숫자 표지는 unverified_terms가 이미 검증
        glued = m.start() and re.match(r'[가-힣A-Za-z]', keep[m.start() - 1]) and not m[0][0].isdigit()
        if m[0].strip() and not glued and (m[0][0].isdigit() or m.re is LIFE_WORD or (m.re is MARK_TOKEN and m['unit'])):
            keep = keep[:m.start()] + ' ' * len(m[0]) + keep[m.end():]   # 같은 자리만 지운다(위치 보존)
    lab = compact(label)
    for clause in _cond_clauses(keep):
        last = clause[-1]
        stem = next((last[:-len(e)] for e in COND_END if last.endswith(e)), last)
        if stem == last and last.endswith('로'):
            stem = last[:-1]                     # v3i: "가자미로" → 가자미
        if INFO_VERB.search(' '.join(clause[:-1] + [stem])):
            continue                             # "가격 알려주시면"은 조건이 아니라 확인 요청
        joined = ' '.join(clause)
        dos = [w for w in clause[:-1] if re.search(r'[가-힣]도$', w)]
        if (re.search(r'(?:있으면|있다면)$', last) and len(dos) == 1 and others
                and not ATTR_WORD.search(joined) and not GRADE_MARK.search(joined) and not re.search(r'\d', joined)):
            x = compact(dos[0])[:-1]
            rest = [w for w in clause[:-1] if w is not dos[0]]
            if (len(x) >= 2 and not re.search(r'(?:것|거|걸)$', x)                         # v3j: "어제 들어온 것도"는 이 품목 조건
                    and not (lab and (lab in x or x in lab)) and not any(x in n for n in names)  # 이 품목 이름의 낱말이면 같은 품목
                    and any(x == o or o in x for o in others)                                # v3k: 후보 다른 상품의 품목어(subjects)일 때만(꾸밈말 '손질'·'향긋함' 제외)
                    and all(compact(w) in SAFE_STEMS or _bare(w) in SAFE_STEMS or compact(w) in ('같이', '함께', '혹시', '실제', '재고')
                            for w in rest)):
                continue                         # v3j: "두부도 있으면"(후보에 두부 상품) = 다른 품목 재고 문의. 판단 못 하면 보류
        if not ATTR_WORD.search(joined) and not GRADE_MARK.search(joined) and not re.search(r'\d', joined):
            cj = compact(joined)
            if any(compact(w).startswith('결제서') for w in clause) and all(_bare(w) in INVOICE_OK for w in clause):
                continue                         # v3i: "결제서에도 같은 품목과 등급으로" = 결제서 표기 요청
            if re.search(r'(?:으로|로)$', last) and not re.search(r'(?:걸|거|것)로$', last):
                b = _bare(last)
                if (b in USE_OK or (b.endswith('용') and b[:-1] in USE_OK)) and all(_use_ok(w, names, lab) for w in clause[:-1]):
                    continue                     # v3i: "조림용으로", "오늘 가족 반찬으로" = 용도(조건 아님)
            if re.search(r'(?:있으면|있다면)$', last) and all(_use_ok(w, names, lab) for w in clause[:-1]):
                continue                         # v3i: "구이나 조림용 생선도 실제 재고 있으면" = 존재 문의
            if re.search(r'아니면$', last) and len(clause) <= 2:
                rest = t[t.find(joined) + len(joined):] if joined in t else ''
                nxt = re.split(r'[.?!\n]', rest, 1)[0]
                other = [m for m in re.findall(r'([가-힣]{2,})(?:은|는)\s', nxt + ' ')
                         if not (lab and lab in compact(m)) and not (names and all(compact(m) in n for n in names))]
                if other and not any(c and c in compact(nxt) for c in [lab] if c):
                    continue                     # v3i: "믹스 아니면 커피는 안 살게요" = 다른 품목 조건
        words = clause[:-1] + ([stem] if stem else [])
        if re.search(r'상관\s*없|무관', ' '.join(clause)):   # "등급 상관없으면": 조건을 푸는 말
            words = [w for w in words if PARTICLE.sub('', compact(w)) not in ('등급', '기한', '크기', '용량')]
        for w in words:
            c = compact(w)
            if not c:
                continue
            forms = {c, PARTICLE.sub('', c), re.sub(r'(?:된|한|인|진|됨)$', '', c)}
            if forms & SAFE_STEMS or any(f and ((names and all(f in n for n in names)) or (lab and f == lab)) for f in forms):
                continue
            bad.append('clause:' + ' '.join(clause))
            break
    if any(ref in compact(keep) for ref in THAT_PRICE):   # v3l ②: 직전 안내가·조건 지칭은 대조할 수 없으니 보류
        bad.append('that_price')
    for w in _free_words(keep):                  # v3k: 조건절 밖 문장도 허용 목록
        if not _free_ok(w, names, lab):
            bad.append('sentence:' + w)
    return bad


def unverified_terms(text, pool, now, label='', others=None):
    """원문 조건 표지 중 이 재고(pool 전부)로 검증하지 못한 것의 목록. 비어 있어야만 풀 수 있다."""
    t = str(text or '')
    bad = []
    if (m := ALWAYS_HOLD.search(t)):
        bad.append('word:' + m[0])
    if (m := SINO_PRICE.search(t)):
        bad.append('price:' + m[0])
    names = [compact(u.get('name')) for u in pool]
    for m in ATTR_WORD.finditer(t):
        word = compact(m[0])
        if not names or not all(word in n for n in names):
            bad.append('attr:' + m[0])
    lives = [u.get('expires_at') for u in pool]
    for m in LIFE_WORD.finditer(t):
        hours = LIFE_WORD_HOURS[m[0]]
        if not LOWER_BOUND.match(t, m.end()) or any(type(e) not in (int, float) or e - now < hours * 3600 for e in lives):
            bad.append('life:' + m[0])
    for m in MARK_TOKEN.finditer(t):
        num, unit = m['num'], (m['unit'] or '').replace(' ', '').casefold()
        start = m.start()
        if start and re.match(r'[가-힣A-Za-z]', t[start - 1]) and not num[0].isdigit():
            continue                                   # 낱말 속 글자("세제", "한상궁", "네요")는 수사가 아니다
        if not num[0].isdigit() and not unit:
            continue                                   # 단위 없는 한글 글자(한·두·세…)는 표지가 아니다
        if num == '한' and t[m.end():m.end() + 2].strip().startswith('번'):
            continue                                   # "한 번에"
        if num == '반' and unit not in TIME_UNIT_HOURS:
            if unit:
                bad.append('half:' + m[0])
            continue
        token = compact(m[0])
        if unit in TIME_UNIT_HOURS:
            value = KO_NUM.get(num) or float(num.replace(',', '')) if num != '반' else 0.5
            hours = float(value) * TIME_UNIT_HOURS[unit] + (TIME_UNIT_HOURS[unit] / 2 if m['half'] else 0)
            if not LOWER_BOUND.match(t, m.end()) or any(type(e) not in (int, float) or e - now < hours * 3600 for e in lives):
                bad.append('life:' + m[0])
            continue
        if unit in ('원', '천원', '만원', '천', '만', 'credit', 'credits', '크레딧'):
            bad.append('price:' + m[0])
            continue
        if not unit:
            bad.append('number:' + m[0])               # "9000까지"처럼 단위 없는 숫자는 확인할 수 없다
            continue
        if token and names and all(token in n for n in names):
            continue                                   # 상품 규격 그대로(2kg·20구·1팩·300g)면 재고가 그 조건을 만족한다
        qty = KO_NUM.get(num) or (int(num) if num.isdigit() else None)
        if unit in ('kg', 'g', 'ml', 'l', '구', '알', '입', '개입', '근'):
            bad.append('size:' + m[0])
            continue
        if qty != 1:
            bad.append('qty:' + m[0])
    return bad + clause_terms(text, pool, label, others)


def conditional_ready(text, rows, interp, subjects, refused, excluded, root=None, now=None):
    """조건부 구매 품목 중, 가게가 그 품목으로 낼 수 있는 A·B 재고(다른 손님 보류 제외)가 전부 손님 조건을 만족하고
    exclude 품목이 섞이지 않은 것만 ({('sku', id): 손님 원문 전체}, 덮은 대상 집합)으로 돌려준다.
    - 대상을 SKU로 고정: 스냅샷과 발급 사이에 같은 대상의 다른 상품이 들어와도 확인한 그 SKU만 발급된다.
    - 조건 문구는 원문 전체: 발급 단계 재검사(필터 turn_item_matches_terms)가 다른 문장의 기한(시간·일)·등급·크기도 다시 본다.
    - 풀기 전에 같은 함수로 대상 재고 전부를 미리 확인한다. 재고를 못 읽거나 오래됐거나 필터를 못 읽으면 ({}, ())."""
    root = root or state_dir()
    now = time.time() if now is None else now
    stock = read(root / 'stock.json', {})
    seen = stock.get('observed_at') if isinstance(stock, dict) else None
    if type(seen) not in (int, float) or not 0 <= now - seen <= STOCK_FRESH_SECONDS:
        return {}, ()
    holds = read(root / 'checkout-reservations.json', None)
    if not isinstance(holds, dict):
        return {}, ()
    try:
        F = runpy.run_path(FILTER_LOGIC)
        terms_ok, item_matches = F['turn_item_matches_terms'], F['turn_item_matches']
    except Exception:
        return {}, ()
    held = {unit for unit, hold in holds.items()
            if isinstance(hold, dict) and type(hold.get('until')) in (int, float) and hold['until'] > now}
    units = [u for group in (stock.get('units_by_sku') or {}).values() if isinstance(group, list)
             for u in group if isinstance(u, dict) and isinstance(u.get('sku'), str)]

    def sellable(u):
        life = u.get('expires_at')
        return (u.get('grade') in ('A', 'B') and u.get('unit') not in held
                and (life is None or (type(life) in (int, float) and life - now >= SALE_LIFE_SECONDS)))

    banned_ids = {e['catalog_id'] for e in interp['exclude'] if e.get('catalog_id')}
    banned_keys = [k for k in (item_key(e) for e in excluded) if len(k) >= 2]
    ready, covered = {}, set()
    turn_labels = {compact(t[1]) for t in subjects(str(text))
                   if isinstance(t, tuple) and len(t) > 1 and len(compact(t[1])) >= 2}   # v3l ①: 원문 품목 명사
    for w in rows:
        cid = w.get('catalog_id')
        if not cid or any(item_key(w['item']) == item_key(e) for e in excluded):
            continue
        for target in subjects(w['item']):
            label = compact(target[1]) if isinstance(target, tuple) and len(target) > 1 else ''
            if target in set(refused) or len(label) < 2:
                continue
            pool = [u for u in units if sellable(u) and (u['sku'] == cid or label in compact(u.get('name')))]
            # 가게가 이 대상으로 낼 수 있는 상품이 LLM이 짚은 그 SKU 하나뿐일 때만(다른 상품이 대신 붙을 여지 없음)
            if {u['sku'] for u in pool} != {cid}:
                continue
            # v3l ①: 손님 턴에 품목 명사가 있으면 대상 재고 이름 전부가 그중 하나를 담아야 한다(LLM 오지정 차단)
            if turn_labels and not all(any(l in compact(u.get('name')) for l in turn_labels) for u in pool):
                continue
            if any(u['sku'] in banned_ids or any(k in compact(u.get('name')) for k in banned_keys) for u in pool):
                continue
            if w.get('grade') and any(u['grade'] > w['grade'] for u in pool):
                continue
            if w.get('life') and any(u.get('expires_at') is not None and u['expires_at'] - now < w['life'] * 3600
                                     for u in pool):
                continue
            if any(size_conflict(str(u.get('name') or ''), str(text)) for u in pool):   # v3c: LLM이 크기를 빠뜨려도 원문 크기로
                continue
            others = [compact(t[1]) for c in candidates(text, stock_rows(root)) if c['id'] != cid   # v3k: 후보 다른 상품의 품목어
                      for t in subjects(c['name']) if isinstance(t, tuple) and len(t) > 1 and len(compact(t[1])) >= 2]
            if unverified_terms(text, pool, now, label, others):   # v3d·v3f: fail-closed(v3f 조건절 허용 목록)
                continue
            floor = life_floor_hours(text)   # v3c: 원문 기한 하한(일·시간)을 대상 재고 전부가 넘어야 한다
            if floor and any(u.get('expires_at') is None or u['expires_at'] - now < floor * 3600 for u in pool):
                continue
            refused_sizes = negated_sizes(text)
            if any(values & refused_sizes.get(group, set())
                   for u in pool for group, values in _sizes(u.get('name')).items()):
                continue
            sku_target = ('sku', cid.casefold())
            # 발급 단계와 같은 함수·같은 문구(원문 전체)로 미리 본다: 거절 대상에 걸리는 재고가 하나라도 있으면 풀지 않고,
            # 원문 조건(기한 시간·일, 등급, 크기, 가격)을 통과하는 재고가 하나도 없으면 풀지 않는다(해제 뒤 결제서 0건 혼선 방지).
            # 통과 못 한 재고는 발급 단계가 같은 함수로 다시 걸러 낸다.
            try:
                if any(item_matches(u, t) for u in pool for t in refused):
                    continue
                if not any(terms_ok(u, {'grade': u.get('grade'), 'expiry': u.get('expires_at')}, sku_target, str(text))
                           for u in pool):
                    continue
            except Exception:
                continue
            ready.setdefault(sku_target, str(text))
            covered.add(target)
    return ready, tuple(covered)


def adjust_denied(denied, stock, interp, text=None):
    """LLM이 후보 목록에서 고른 원하는 SKU만 거부에서 뺀다. 이름이 품목 낱말을 포함해야 하고, 전부 거부(정보만)면 손대지 않는다.
    v2: exclude와 충돌하는 want·원문에서 부정된 품목·원문 크기와 안 맞는 SKU는 풀지 않는다(text가 있을 때)."""
    if not interp or interp.get('confidence', 0) < MIN_CONFIDENCE or not denied:
        return denied
    skus = {row.get('sku') for row in stock}
    if skus and skus <= set(denied):
        return denied
    names = {row.get('sku'): compact(row.get('name')) for row in stock}
    raw_names = {row.get('sku'): str(row.get('name') or '') for row in stock}
    banned = {e['catalog_id'] for e in interp['exclude'] if e.get('catalog_id')}
    keys = [k for k in (item_key(e.get('item')) for e in interp['exclude']) if len(k) >= 2]
    banned |= {sku for sku, name in names.items() if any(k in name for k in keys)}
    release = set()
    for w in interp['want']:
        cid = w.get('catalog_id')
        if conflicts(w, interp['exclude']):
            continue
        said = [x['item'] for x in interp['want']]
        if text is not None and (truly_refused(w['item'], text, said) or size_conflict(raw_names.get(cid, ''), text)
                                 or any(word in names.get(cid, '') and truly_refused(word, text, said)
                                        for word in FAMILY_WORDS + tuple(WORD.findall(raw_names.get(cid, ''))))):
            continue
        if cid and cid in denied and cid not in banned and any(
                len(compact(word)) >= 2 and compact(word) in names.get(cid, '') for word in WORD.findall(w['item'])):
            release.add(cid)
    return set(denied) - release if release else denied


def board_line(root=None, now=None, hours=24):
    """상황판용: 최근 호출 수·폴백 비율·p95 지연."""
    root = root or state_dir()
    now = now or time.time()
    rows = []
    try:
        for line in (root / 'intent-llm-events.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if row.get('event') == 'llm_intent' and row.get('at', 0) >= now - hours * 3600:
                rows.append(row)
    except (OSError, ValueError):
        pass
    if not rows:
        return f'LLM 해석(207) {hours}h 호출 0'
    ms = sorted(r.get('ms', 0) for r in rows)
    p95 = ms[min(len(ms) - 1, int(len(ms) * 0.95))]
    fallback = sum(1 for r in rows if r.get('fallback'))
    return f'LLM 해석(207) {hours}h 호출 {len(rows)} · 폴백 {fallback / len(rows):.0%} · p95 {p95 / 1000:.1f}s'


def run(args, kit):
    return {'mode': 'LLM reads ambiguous sentences only; rules decide; any failure keeps the rule result'}
