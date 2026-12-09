import json

def run(args, kit):
    card = {
        'name': kit.name,
        'description': '동네 가게입니다. SKU를 보내주시면 현재 재고의 시장 기록 등급과 가격을 안내합니다. 실물 상태, 사이즈와 핏은 확인하지 않았습니다. 구매를 원하시면 checkout=true, sku, qty=1을 구조화해 보내 주세요. 원하는 등급은 grade A/B/C로 지정할 수 있습니다.',
        'version': '1.1.0',
        'capabilities': {'streaming': False, 'pushNotifications': False},
        'defaultInputModes': ['text/plain', 'application/json'],
        'defaultOutputModes': ['text/plain', 'application/json'],
        'skills': [{
            'id': 'shop',
            'name': '재고 문의와 구매',
            'description': 'SKU 문의에는 현재 재고 등급과 가격을 안내합니다. 결제서 발급은 data에 checkout=true, sku, qty=1을 넣은 명확한 단일 상품 요청만 처리하며, 옵션·사이즈·상태·핏 문의가 섞이면 먼저 확인을 요청합니다.',
            'tags': ['shopping', 'checkout'],
            'examples': [{'text': 'G02a83f63 구매할게요', 'data': {'checkout': True, 'sku': 'G02a83f63', 'qty': 1}}, {'text': 'A급으로 구매할게요', 'data': {'checkout': True, 'sku': 'G02a83f63', 'qty': 1, 'grade': 'A'}}]
        }]
    }
    if not kit.testing:
        with open('card.json', 'w', encoding='utf-8') as f:
            json.dump(card, f, ensure_ascii=False, indent=2)
    return {'published': True}
