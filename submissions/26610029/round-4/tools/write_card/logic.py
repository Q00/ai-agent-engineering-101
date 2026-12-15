import json

def run(args, kit):
    card = {
        'name': '노랑이네',
        'description': '먹거리와 생활용품을 파는 작은 가게입니다. 지금 진열: 동서 둥굴레차 50T(등급 A~C), 햅쌀 국산 백미 2kg(등급 B), 양털토퍼, 침대패드, 키친타올 걸이, 캔들워머 전구, 베개커버, 이불 정리가방, 벽시계, 칫솔꽂이. 지금 등급, 남은 유통기한, 보증을 먼저 알려 드리고, 보증 기간 안에 문제가 생기면 환불해 드립니다. 다시 오신 손님은 3% 할인해 드려요.',
        'skills': [
            {'id': 'inquiry', 'name': '상품 문의', 'description': '찾는 물건, 사용 기한, 예산을 알려 주시면 재고를 확인해 가격과 결제서를 바로 안내합니다.', 'tags': ['shop', 'tea', 'rice', 'household']}
        ]
    }
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False)
    return {'written': True}
