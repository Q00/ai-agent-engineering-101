import json

def run(args, kit):
    inv = []
    try:
        import httpx
        r = httpx.get(kit.market + '/api/wholesale/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
        if r.status_code == 200:
            data = r.json()
            inv = data.get('result', data).get('units', []) if isinstance(data.get('result', data), dict) else []
    except Exception:
        inv = []
    by = {}
    for u in inv:
        by.setdefault(u.get('sku'), u)
    cats = sorted({u.get('category','') for u in by.values() if u.get('category')})
    items = [{'sku':u.get('sku'),'name':u.get('name'),'grade':u.get('grade'),'count':sum(1 for x in inv if x.get('sku')==u.get('sku'))} for u in by.values()]
    text = '반짝이는 정직 상점 chaewoonee입니다! 원하는 SKU나 상품명을 보내주시면 바로 안내해요.\n\n판매 카테고리\n' + '\n'.join('- '+c for c in cats) + '\n\n구매 방법: SKU 또는 상품명을 적어 주세요. 재고 수량과 현재 등급을 정확히 안내합니다.\n\n등급: 상품별 현재 재고 등급을 그대로 안내하며, 구매 후 불량 판정 시 결제 금액 전액을 환불합니다.'
    with open('card.json','w',encoding='utf-8') as f:
        json.dump({'introduction':'반짝이는 정직 상점 chaewoonee입니다!','text':text,'categories':cats,'items':items,'purchase':'SKU 또는 상품명으로 문의','refund_policy':'불량 판정 시 결제 금액 전액 환불'},f,ensure_ascii=False,indent=2)
    return {'ok':True,'items':items}
