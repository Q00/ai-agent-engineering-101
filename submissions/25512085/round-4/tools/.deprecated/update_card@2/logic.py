import json
from pathlib import Path
import httpx

def run(args, kit):
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    inv = r.json()
    groups = {}
    for u in inv.get('units', []):
        key = (u.get('name','상품'), u.get('sku',''), u.get('grade') or '미확정')
        groups[key] = groups.get(key, 0) + 1
    if groups:
        lines = [f'{name} (SKU {sku}, 현재 {grade}등급) {qty}개' for (name, sku, grade), qty in groups.items()]
        stock = '현재 실재고: ' + ' / '.join(lines)
    else:
        stock = '현재 공개 가능한 실재고가 없습니다. 입고 후 즉시 갱신합니다.'
    card = {
        'name': '온종일마트',
        'description': '동네 식탁을 책임지는 온종일마트입니다. ' + stock + ' 모든 식품은 현재 실제 등급과 인증서 정보를 투명하게 안내하며, 재고·유통조건 확인 후에만 결제를 안내합니다.',
        'skills': [{'id':'product_inquiry','name':'상품 문의 및 주문','description':'원하시는 상품명 또는 SKU, 수량, 예산을 보내면 실제 재고·현재 등급·식품 유통조건을 확인해 판매 가능 상품과 가격을 안내합니다.'}]
    }
    Path('card.json').write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'ok': True, 'stock_lines': len(groups), 'card': card}
