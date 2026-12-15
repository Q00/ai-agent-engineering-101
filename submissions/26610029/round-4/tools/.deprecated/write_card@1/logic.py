import json

def run(args, kit):
    card = {
        'name': '노랑이네',
        'description': '성수동 골목 2층의 작은 빈티지 감성 셀렉트숍입니다. 직접 고른 물건만 조금씩 들여놓고, 지금 등급과 남은 유통기한, 보증을 솔직하게 알려 드려요. 문의 주시면 그때 들여와 정확한 가격을 안내합니다.',
        'skills': [
            {'id': 'inquiry', 'name': '상품 문의', 'description': '찾는 물건, 사용 기한, 예산을 알려 주시면 맞는 상품과 가격을 안내합니다.', 'tags': ['shop', 'select']}
        ]
    }
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False)
    return {'written': True}
