import fcntl
import json
import math
import os
import re
import time
import uuid
from pathlib import Path

import httpx


SKU = r'(?<![A-Za-z0-9])G[0-9a-fA-F]{8}(?![A-Za-z0-9])'
QUANTITY = r'\d+(?:\.\d+)?\s*(?:kg|g|구|입|미)'
PRICE_LIMIT = r'(?:가격\s*)?([0-9,]+)\s*(?:원|크레딧|credits)\s*(이하|이상|미만|초과)'
DENIAL = r'결제서[^.!?]{0,30}(보류|금지|발급하지|보내지|불필요|필요\s*없|알려주세요)'
CONDITIONS = r'|말고|제외|거부|대체|작은|작게|이상|이하|미만|초과|일치|확인\s*필수|\d+\s*[~～-]\s*\d+|신선|냉동|보관\s*상태'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def norm(value):
    return re.sub(r'[^가-힣a-z0-9]', '', str(value).lower())


def completed(message):
    return {'reply': message, 'state': 'completed'}


def run(args, kit):
    original = str(args.get('text', ''))
    now = time.time()
    try:
        if kit.testing:
            inventory = read('test_handler_inventory.json')
        else:
            response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=7)
            response.raise_for_status()
            inventory = response.json()
        prices = read('test_prices.json' if kit.testing else 'prices.json')
    except (OSError, ValueError, httpx.HTTPError):
        return completed('재고나 가격을 확인하지 못했습니다. 다시 문의해 주세요.')
    excluded = re.findall(r'([가-힣]{2,})\s*(?:말고|제외)', original)
    text = re.sub(r'[가-힣]{2,}\s*(?:말고|제외)', '', original)
    compact = norm(text)
    requested = set(re.findall(SKU, original))
    explicit = bool(requested)
    units = inventory.get('units', [])
    for unit in units:
        name = norm(unit.get('name', ''))
        if len(name) >= 8 and name in compact:
            requested.add(unit.get('sku'))
    if not requested:
        words = re.findall(r'[가-힣A-Za-z0-9]+', text)
        ignored = {'국내산', '냉장', '손질', '상품', '재고', '가격', '등급', '가족', '상품명', '실제', '먹을', '기한', '판매', '확인', '제품', '포장', '가정용', '신선', '국산'}
        suffixes = ('이', '가', '을', '를', '은', '는', '도', '이나', '나', '과', '와', '로', '으로', '하고', '랑')
        quantities = re.findall(QUANTITY, text, re.I)
        for unit in units:
            name = unit.get('name', '')
            hits = [word for word in re.findall(r'[가-힣]{2,}', name) if word not in ignored and any(value == word or (value.startswith(word) and value[len(word):] in suffixes) for value in words)]
            if (len(hits) >= 2 and sum(map(len, hits)) >= 6) or (hits and any(norm(q) in norm(name) for q in quantities)):
                requested.add(unit.get('sku'))
    named = [unit for unit in units if unit.get('sku') in requested and not any(word in unit.get('name', '') for word in excluded)]
    requested = {unit.get('sku') for unit in named}

    def urgent(unit):
        discounts = prices.get('_urgent_units', {})
        value = discounts.get(unit['unit']) if isinstance(discounts, dict) else None
        expiry = unit.get('expires_at')
        if type(value) is int and value * 99 > 21000 and isinstance(expiry, (int, float)) and 0 < expiry - now < 5400:
            return value
        return None

    def price(unit):
        cost = unit.get('cost')
        if not isinstance(cost, (int, float)):
            return None
        discounted = urgent(unit)
        if discounted is not None:
            return discounted
        entry = prices.get(unit.get('sku'), {})
        grade_entry = entry.get(unit.get('grade')) if isinstance(entry, dict) else None
        median = grade_entry.get('price') if isinstance(grade_entry, dict) else None
        return max(math.ceil((cost + 210) / .99), math.ceil(median if isinstance(median, (int, float)) else cost * 1.2))

    def info(unit):
        certificate = (unit.get('cert') or {}).get('cert') or {}
        cert_grade = certificate.get('grade') or ('미기재' if 'grade' in certificate else '미확인')
        expiry = unit.get('expires_at')
        left = f'{max(0, expiry - now) / 3600:.1f}시간' if isinstance(expiry, (int, float)) else ('기한 없음' if unit.get('kind') == 'goods' else '미확인')
        amount = price(unit)
        price_text = f'{amount:,} 크레딧' if amount is not None else '미확인'
        return f"{unit.get('name')} · 재고 {unit.get('grade')}등급 · 인증서 등급 {cert_grade} · 남은 기한 {left} · 가격 {price_text}"

    message = '\n'.join(info(unit) for unit in named[:8]) if named else '정확한 상품명이나 상품번호를 알려주시면 재고와 가격을 확인하겠습니다.'
    unchecked = ' 보관 상태와 포장 상태는 확인하지 않았습니다.'
    if not named and explicit:
        return completed('말씀하신 상품번호는 현재 재고에 없습니다.')
    if re.search(r'사이즈|치수|\b\d{2,3}\s*mm\b', text, re.I):
        return completed(message + ' 선택 가능한 사이즈는 재고 기록에서 확인하지 못했습니다.' + unchecked)
    asked = re.search(r'결제서.{0,30}(부탁|보내|발급|주세요|요청)', text)
    approx = re.search('(' + QUANTITY + r')\s*안팎', text, re.I)
    deny_explicit = re.search(DENIAL, text, re.I)
    deny = re.search(DENIAL + CONDITIONS + ('' if approx else '|소량'), text, re.I)
    if re.search(r'안\s*(?:사|살|삽|원)|아니|않|못\s*(?:사|살)', text) and not re.search(r'C\s*등급|서명\s*확인', text, re.I):
        deny = True
    limits = re.findall(PRICE_LIMIT, text, re.I)
    limitless = re.sub(PRICE_LIMIT, '', text, flags=re.I)
    if limits:
        deny = deny_explicit or re.search(DENIAL + CONDITIONS + r'|소량|안|않|아니|못|없|제외|빼|거절|싫', limitless, re.I)
    if re.search(r'[AB]\s*등급\s*(?:만|이상|이어야|아니면)|(?:가격|원|개|수량|무게|크기|사이즈).{0,12}(?:이하|이상|미만|초과|까지|만|맞춰)', limitless, re.I):
        deny = True
    if '다른' in text and not explicit and not re.search(r'(?:이나|또는|혹은)\s*다른', text):
        deny = True
    codes = list(re.finditer(SKU, text))
    choice = len(requested) == 2 and len(codes) == 2 and {match.group() for match in codes} == requested and re.search(r'^(?:\)|\s)*(?:이나|나|또는|혹은)\s*[^,;.!?]{0,100}$', text[codes[0].end():codes[1].start()])
    if not asked or deny or (len(requested) != 1 and not choice):
        return completed(message + unchecked)
    grades = {grade.upper() for grade in re.findall(r'(?<![A-Za-z])([ABC])\s*등급', text, re.I)}
    excludes_c = re.search(r'C\s*등급', text, re.I) and re.search(r'안\s*(사|살|삽)|않|아니', text)
    banned = {grade.upper() for grade in re.findall(r'(?<![A-Za-z])([ABC])\s*(?:등급)?\s*(?:은|는|을|를)?\s*(?:말고|제외|빼고|안\s*(?:사|살|삽))', original, re.I)}
    if excludes_c:
        grades.discard('C')
        banned.add('C')
    exact_prices = {int(value.replace(',', '')) for value in re.findall(r'(?<![\d,])(\d[\d,]*)\s*(?:원|크레딧|credits)(?!\s*(?:이하|이상|미만|초과))', text, re.I)}
    hours = [float(value) for value in re.findall(r'(\d+(?:\.\d+)?)\s*시간\s*(?:남|정도)', text)]
    uses = set(re.findall(r'[가-힣]{2,6}용', text)) - {'가정용', '가족용'}
    try:
        held = read('archive/gen1-20261128/cutover.json')['held']
        if not isinstance(held, (list, dict)):
            raise ValueError('held')
        path = 'test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
        with open(path, 'r+', encoding='utf-8') as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            locks = json.load(file)
            if not isinstance(locks, dict):
                raise ValueError('locks')
            for unit in named:
                uid = unit.get('unit')
                expiry = unit.get('expires_at')
                grade = unit.get('grade')
                amount = price(unit)
                name = unit.get('name', '')
                valid_expiry = (unit.get('kind') == 'goods' and expiry is None) or (isinstance(expiry, (int, float)) and expiry > now)
                if not uid or uid in held or uid in locks or not valid_expiry or grade not in ('A', 'B', 'C') or amount is None:
                    continue
                if amount < math.ceil((unit['cost'] + 210) / .99) and amount != urgent(unit):
                    continue
                if (approx and norm(approx.group(1)) not in norm(name)) or ('냉장' in text and '냉장' not in name) or any(use not in name for use in uses):
                    continue
                comparisons = {'이하': lambda bound: amount <= bound, '이상': lambda bound: amount >= bound, '미만': lambda bound: amount < bound, '초과': lambda bound: amount > bound}
                if any(not comparisons[op](int(value.replace(',', ''))) for value, op in limits):
                    continue
                if grade in banned or (grades and grades != {grade}) or (exact_prices and exact_prices != {amount}):
                    continue
                if re.search(r'짧|임박|넉넉|충분', text) and isinstance(expiry, (int, float)) and expiry - now < 43200:
                    continue
                if hours and (not isinstance(expiry, (int, float)) or any(abs((expiry - now) / 3600 - hour) > 1 for hour in hours)):
                    continue
                issued = int(time.time())
                checkout_id = 'co-' + uuid.uuid4().hex[:12]
                payload = {'id': checkout_id, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': unit['sku'], 'price': amount, 'task': args.get('task_id') or 't-' + uuid.uuid4().hex[:12], 'currency': 'credits', 'iat': issued, 'unit': uid, 'warranty_hours': 0, 'cert': unit.get('cert'), 'claim': grade}
                token = kit.sign_jwt(payload, 'shop')
                locks[uid] = [checkout_id, issued]
                file.seek(0)
                json.dump(locks, file, ensure_ascii=False)
                file.truncate()
                file.flush()
                os.fsync(file.fileno())
                return {**completed(info(unit) + ' 결제서를 보내드립니다.' + unchecked), 'data': {'checkout_jwt': token, 'payload': payload}}
    except (OSError, ValueError, KeyError, RuntimeError):
        return completed(message + ' 예약 상태 확인에 실패했습니다.' + unchecked)
    return completed(message + ' 조건에 맞는 예약 가능 재고를 확인하지 못했습니다.' + unchecked)


def handler(args, kit):
    return run(args, kit)
