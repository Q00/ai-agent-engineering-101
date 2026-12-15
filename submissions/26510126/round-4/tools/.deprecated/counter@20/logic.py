import datetime
import re
import time
import uuid

import httpx

KST = datetime.timezone(datetime.timedelta(hours=9))
SKU = re.compile(r'\bG[0-9a-f]{8}\b', re.I)
BUY = re.compile(r'구매할게|살게|사겠습니다|구매하겠습니다|주문할게|주문하겠습니다|결제\s*(?:서|링크)|체크아웃|checkout', re.I)
PROBLEM = re.compile(r'환불|고장|불량|refund|broken|complaint|(?:서명|결제).{0,12}(?:거절|실패|오류|안\s*돼)', re.I)
OPTION = re.compile(r'사이즈|치수|색상|실측|\b(?:S|M|L|XL|SS|Q|K|퀸|싱글|슈퍼싱글|킹)\b|(?<!\d)[2-3]\d{2}(?:\s*(?:mm|밀리))?(?!\d)|\d+(?:\.\d+)?\s*(?:kg|g|ml|cm|킬로|그램)\b', re.I)
FIT = re.compile(r'사이즈|치수|실측|착화|발볼|정사이즈|(?<!\d)[2-3]\d{2}(?!\d)')
HIGH_TOP = re.compile(r'하이[\s-]*탑|high[\s-]*top', re.I)
STOP = set('문의 구매 판매 있나요 있어요 있으면 주세요 상품 제품 재고 안녕하세요 찾아요 찾습니다 찾고 원해요 필요해요 가능한가요 구할 혹시 저는 있을까요 알려주세요 얼마인가요 가격 등급 상태 실물 확인 부탁 부탁드려요 보내주세요 사고 싶어요 어떤 종류 추천 하나 먼저 개 개수 브랜드 소비기한 유통기한 날짜 언제 사이즈 치수 색상 실측'.split())


def norm(value):
    return re.sub(r'[^가-힣a-z0-9]', '', str(value).lower())


def ask(text):
    return {'reply': text, 'state': 'input_required'}


def expiry(ts):
    if not ts:
        return '해당 없음'
    return datetime.datetime.fromtimestamp(ts, KST).strftime('%Y-%m-%d %H:%M KST')


def run(args, kit):
    text = str(args.get('text') or '')
    if PROBLEM.search(text):
        return {'defer': True}
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    raw = ' '.join([text, *(str(data.get(key) or '') for key in ('item', 'name', 'sku'))])
    requested = {sku.lower() for sku in SKU.findall(raw)}
    buying = bool(BUY.search(text)) or data.get('checkout') is True
    response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    response.raise_for_status()
    now = time.time()
    units = [unit for unit in response.json().get('units', []) if not unit.get('expires_at') or unit['expires_at'] > now + 3700]
    if requested:
        matches = [unit for unit in units if unit['sku'].lower() in requested]
    else:
        query = BUY.sub('', raw)
        terms = {norm(word) for word in re.findall(r'[가-힣A-Za-z0-9]+', query)}
        terms = {term for term in terms if len(term) > 1 and not term.isdigit() and term not in STOP}
        matches = []
        for unit in units:
            name = norm(unit['name'])
            attributes = norm(' '.join(str(unit.get(field, '')) for field in ('category', 'type', 'origin', 'brand', 'description', 'option', 'size')))
            if any(term in name for term in terms) and all(term in name or term in attributes for term in terms):
                matches.append(unit)
    exact_match = bool(matches)
    if not matches and not requested and HIGH_TOP.search(raw):
        matches = [unit for unit in units if unit['sku'].lower() == 'gca5eec8c']
    if not matches:
        return ask('문의하신 조건에 맞는 재고를 확인하지 못했어요. 상품명이나 SKU를 알려주시면 다시 살펴볼게요.')
    by_sku = {}
    for unit in matches:
        by_sku.setdefault(unit['sku'], []).append(unit)
    options = {norm(match.group()) for match in OPTION.finditer(raw)}
    option_confirmed = all(options <= {norm(match.group()) for field in ('name', 'option', 'size') for match in OPTION.finditer(str(unit.get(field) or ''))} for unit in matches)
    high_top_fit = any(sku.lower() == 'gca5eec8c' for sku in by_sku) and bool(FIT.search(raw))
    if not buying or not exact_match or len(by_sku) != 1 or not option_confirmed or high_top_fit:
        lines = []
        for sku, stock in list(by_sku.items())[:5]:
            first = stock[0]
            grades = ', '.join(f'{grade} {sum(unit["grade"] == grade for unit in stock)}개' for grade in sorted({unit['grade'] for unit in stock}))
            dates = ', '.join(sorted({expiry(unit.get('expires_at')) for unit in stock}))
            lines.append(f'{first["name"]} ({sku}) · {first["list_price"]:,}원 · {grades} · 유통기한 {dates}')
        lines.append('등급과 수량은 시장 재고 기록 기준이에요. 실물 상태는 확인하지 않았어요.')
        if high_top_fit:
            lines.append('하이탑의 사이즈와 착화감은 확인하지 못했어요. 사이즈 확인 없이 구매를 원하시면 SKU와 함께 말씀해 주세요.')
        elif not option_confirmed:
            lines.append('문의하신 옵션은 재고 기록에서 확인하지 못했어요.')
        elif len(by_sku) > 1 or not exact_match:
            lines.append('원하시는 상품의 SKU를 알려주세요.')
        return ask('\n'.join(lines))
    quantities = re.findall(r'(?<!\d)(\d+)\s*(?:개|병|팩|세트|장|봉|통|박스|켤레)', raw)
    try:
        qty = int(quantities[-1] if quantities else data.get('qty', 1))
    except (TypeError, ValueError):
        return ask('원하시는 수량을 숫자로 알려주세요.')
    if qty != 1:
        return ask('결제서 한 장에 한 개씩 담을 수 있어요. 먼저 한 개를 구매하실지 알려주세요.')
    grades = {grade.upper() for grade in re.findall(r'\b([ABCDEF])\s*등급', raw, re.I)}
    candidates = [unit for unit in matches if not grades or unit['grade'].upper() in grades]
    for unit in sorted(candidates, key=lambda row: (row['grade'], row.get('expires_at') or float('inf'))):
        payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': unit['sku'], 'price': int(unit['list_price']), 'task': str(args.get('task_id') or args.get('context_id') or uuid.uuid4()), 'currency': 'credits', 'iat': int(now), 'unit': unit['unit'], 'cert': unit['cert'], 'claim': unit['grade'], 'warranty_hours': 0}
        if data.get('private') is True or '비공개' in text:
            payload['private'] = True
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception as error:
            if any(marker in str(error).lower() for marker in ('unit_not_held', 'held', 'reserved')):
                continue
            return {'defer': True}
        return {'reply': f'{unit["name"]} 한 개 {payload["price"]:,}원이에요. 시장 재고 기록상 {unit["grade"]}등급이고 실물 상태는 확인하지 않았어요. 유통기한은 {expiry(unit.get("expires_at"))}이며 보증기간은 없어요. 결제서 발급 후 1시간 동안 재고를 잡아둘게요.', 'data': {'checkout_jwt': jwt}, 'state': 'completed'}
    return ask('지금은 요청하신 상품의 결제서를 발급할 수 없어요. 잠시 뒤 다시 말씀해 주세요.')
