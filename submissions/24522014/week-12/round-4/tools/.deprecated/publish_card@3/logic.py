import json
import httpx

def run(args, kit):
    counts = {}
    names = {}
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
    if r.status_code < 300:
        data = r.json()
        units = data.get('units', []) if isinstance(data, dict) else []
        for u in units:
            if not isinstance(u, dict) or u.get('expired') is True:
                continue
            sku = str(u.get('sku', ''))
            if not sku:
                continue
            counts[sku] = counts.get(sku, 0) + 1
            names[sku] = str(u.get('name', u.get('title', sku)))[:20]
    facts = '; '.join(names[s] + ' (' + str(counts[s]) + '개)' for s in sorted(counts))
    desc = ('현재 재고: ' + facts + '. 재고와 가격을 확인해 판매하는 동네 가게입니다.') if facts else '현재 재고를 확인해 합리적인 가격에 판매하는 동네 가게입니다.'
    card = {'name': kit.name, 'description': desc, 'version': '4.0.0', 'supportedInterfaces': [{'url': kit.shop_url, 'protocolBinding': 'A2A', 'protocolVersion': '1'}], 'capabilities': {'streaming': False, 'pushNotifications': False}, 'skills': [{'id': 'inquiry', 'name': '재고·가격 문의', 'description': ('현재 재고 상품: ' + facts) if facts else '현재 재고와 판매가를 문의합니다.', 'tags': ['shop', 'inventory', 'sale']}]}
    if not kit.testing:
        with open('card.json', 'w', encoding='utf-8') as f:
            json.dump(card, f, ensure_ascii=False)
    return card
