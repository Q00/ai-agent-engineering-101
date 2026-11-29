import json

def run(args, kit):
    desc = args.get('description') or '동네 골목에서 오래 장사한 가게 olstjr입니다. 과자와 식료품을 주로 취급하며, 등급과 유통기한은 있는 그대로 알려드리고 원가 아래로는 팔지 않습니다.'
    card = {
        'name': kit.name,
        'description': desc,
        'skills': [
            {'id': 'sell_food', 'name': '식료품 판매', 'description': '과자 등 장기 보관 식품을 등급과 유통기한을 밝혀 판매합니다.'}
        ]
    }
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False)
    return {'ok': True, 'written': 'card.json'}
