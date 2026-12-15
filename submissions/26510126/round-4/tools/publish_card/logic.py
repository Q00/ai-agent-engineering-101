import json

import httpx


def run(args, kit):
    if not kit.testing:
        response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        response.raise_for_status()
        if not isinstance(response.json().get('units'), list):
            raise ValueError('Inventory response has no unit list')

    card = {
        'name': kit.name,
        'description': '상품명이나 SKU를 보내주시면 재고 등급과 가격을 확인해 드립니다. 실물 상태와 사이즈는 미확인입니다. 결제서에는 선택한 등급이 표시됩니다. 보증 0시간이며 별도 반품·교환 조건은 제공하지 않습니다.',
        'version': '1.3.6',
        'capabilities': {'streaming': False, 'pushNotifications': False},
        'defaultInputModes': ['text/plain', 'application/json'],
        'defaultOutputModes': ['text/plain', 'application/json'],
        'skills': [{
            'id': 'shop',
            'name': '재고 문의와 구매',
            'description': '상품명이나 SKU로 문의해 주세요. 안내받은 조건으로 구매하시려면 SKU 등급 가격원 구매 형식으로 보내 주세요. 재고를 확인한 뒤 결제서를 드립니다.',
            'tags': ['shopping'],
            'examples': ['상품명이나 SKU로 재고와 가격 문의', 'SKU 등급 가격원 구매'],
        }],
    }
    if not kit.testing:
        with open('card.json', 'w', encoding='utf-8') as file:
            json.dump(card, file, ensure_ascii=False, indent=2)
    return {'published': not kit.testing, 'card': card}
