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
        'description': 'SKU를 보내주시면 현재 재고 기록의 등급과 가격을 안내합니다. 사이즈·핏·실물 상태·용도 적합성은 별도 확인하지 않았습니다. 보증은 0시간이며 반품·교환 조건은 제공하지 않습니다. 명확한 단일 SKU 구매 요청에만 결제서를 발급합니다.',
        'version': '1.2.0',
        'capabilities': {'streaming': False, 'pushNotifications': False},
        'defaultInputModes': ['text/plain', 'application/json'],
        'defaultOutputModes': ['text/plain', 'application/json'],
        'skills': [{'id':'shop','name':'재고 문의와 구매','description':'단일 SKU와 수량 1의 명시적 구매 요청에 현재 시장 등급과 가격으로 결제서를 발급합니다. 등급은 A/B/C로 지정할 수 있습니다.','tags':['shopping','checkout'],'examples':examples}]
    }
    if not kit.testing:
        with open('card.json','w',encoding='utf-8') as f:
            json.dump(card,f,ensure_ascii=False,indent=2)
    return {'published': True, 'sku_count': len(skus)}
