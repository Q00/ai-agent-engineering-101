import json
import math
import re
import time
from pathlib import Path

import httpx


def run(args, kit):
    text = str(args.get('text', ''))
    now = time.time()
    try:
        if kit.testing:
            inventory = json.loads(Path('test_handler_inventory.json').read_text(encoding='utf-8'))
        else:
            response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=7)
            response.raise_for_status()
            inventory = response.json()
        price_path = Path('test_prices.json' if kit.testing else 'prices.json')
        prices = json.loads(price_path.read_text(encoding='utf-8'))
    except (OSError, ValueError, httpx.HTTPError):
        return {'reply': '재고나 가격을 확인하지 못했습니다. 다시 문의해 주세요.', 'state': 'completed'}

    def normalize(value):
        return re.sub(r'[^가-힣a-z0-9]', '', value.lower())

    compact = normalize(text)
    skus = {sku.lower() for sku in re.findall(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])', text, re.I)}
    ignored = {'국내산', '국산', '냉장', '냉동', '신선', '상품', '제품', '소포장', '대용량', '가정용', '한입', '프리미엄', '신선식품'}
    replies = []
    for unit in inventory.get('units', []):
        name = unit.get('name') or ''
        sku = unit.get('sku') or ''
        words = set(re.findall(r'[가-힣]{2,}', name)) - ignored
        matched = {word for word in words if word in text}
        if sku.lower() not in skus and not (len(normalize(name)) >= 4 and normalize(name) in compact) and len(matched) < 2 and not any(len(word) >= 3 for word in matched):
            continue
        expiry = unit.get('expires_at')
        if isinstance(expiry, (int, float)) and expiry <= now:
            continue
        grade = unit.get('grade') or '미확인'
        cert = (unit.get('cert') or {}).get('cert') or {}
        cert_grade = cert.get('grade') or ('미기재' if 'grade' in cert else '미확인')
        if isinstance(expiry, (int, float)):
            left = f'{(expiry - now) / 3600:.1f}시간'
        else:
            left = '기한 없음' if unit.get('kind') == 'goods' else '미확인'
        cost = unit.get('cost')
        price_text = '미확인'
        if isinstance(cost, (int, float)):
            entry = prices.get(sku, {})
            median = None
            if isinstance(entry, dict):
                median = entry.get(grade)
                if entry.get('grade') == grade:
                    median = entry.get('price', median)
                if isinstance(median, dict):
                    median = median.get('price', median.get('median'))
            price = max(math.ceil((cost + 210) / 0.99), math.ceil(median if isinstance(median, (int, float)) else cost * 1.2))
            urgent = prices.get('_urgent_units', {}).get(unit.get('unit'))
            if type(urgent) is int and urgent * 0.99 > 210 and isinstance(expiry, (int, float)) and 0 < expiry - now < 5400:
                price = urgent
            price_text = f'{price:,} 크레딧'
        replies.append(f'{name} · 재고 등급 {grade} · 인증서 등급 {cert_grade} · 남은 기한 {left} · {price_text}')
    if not replies:
        return {'reply': '문의하신 상품의 재고를 확인하지 못했습니다. 상품명이나 상품번호를 알려주세요.', 'state': 'completed'}
    return {'reply': '\n'.join(replies) + '\n현재 재고와 가격을 안내드렸습니다. 보관 상태와 포장 상태는 확인하지 않았습니다.', 'state': 'completed'}


def handler(args, kit):
    return run(args, kit)
