import json
import httpx

def run(args, kit):
    skus = []
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
        if r.status_code == 200:
            for unit in r.json().get('units', []):
                sku = str(unit.get('sku') or '')
                if sku and sku not in skus:
                    skus.append(sku)
    except Exception:
        pass
    examples = []
    if skus:
        examples.append({'text': skus[0] + ' 구매', 'data': {'checkout': True, 'sku': skus[0], 'qty': 1}})
    card = {
        'name': kit.name,
        'description': 'SKU를 보내주시면 현재 재고에 기록된 등급과 가격을 안내합니다. 실물 상태, 사이즈와 핏은 별도 확인하지 않았습니다. 구매 요청은 단일 SKU와 수량 1을 명시해 주세요.',
        'version': '1.1.1',
        'capabilities': {'streaming': False, 'pushNotifications': False},
        'defaultInputModes': ['text/plain', 'application/json'],
        'defaultOutputModes': ['text/plain', 'application/json'],
        'skills': [{
            'id': 'shop',
            'name': '재고 문의와 구매',
            'description': '명확한 단일 SKU 구매 요청에 checkout=true, sku, qty=1 형식의 결제서를 발급합니다. 등급은 A/B/C로 지정할 수 있습니다.',
            'tags': ['shopping', 'checkout'],
            'examples': examples
        }]
    }
    if not kit.testing:
        with open('card.json', 'w', encoding='utf-8') as f:
            json.dump(card, f, ensure_ascii=False, indent=2)
    return {'published': True, 'sku_count': len(skus)}
