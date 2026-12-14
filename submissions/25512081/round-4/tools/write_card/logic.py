import json

def run(args, kit):
    desc = args.get('description') or '동네 생활용품·식료품 가게 kimauve. 손님이 무엇을 왜 사려는지 먼저 묻고, 재고와 현재 등급·유통기한을 확인한 뒤에만 값을 부릅니다. 등급은 지금 등급 그대로 말하며, 고장 나면 약속한 보증대로 환불합니다.'
    card = {
        'name': kit.name,
        'description': desc,
        'version': '1.0.0',
        'skills': [
            {'id': 'ask_stock', 'name': '재고·가격 문의', 'description': '찾는 물건과 용도를 알려주시면 재고, 현재 등급, 유통기한, 가격을 답합니다.', 'tags': ['shop', 'stock'], 'examples': ['계란 있나요?']},
            {'id': 'warranty', 'name': '보증·환불', 'description': '고장 나면 약속한 보증 기간 안에 환불합니다.', 'tags': ['warranty', 'refund'], 'examples': ['산 물건이 고장 났어요']}
        ]
    }
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False)
    return {'written': True}
