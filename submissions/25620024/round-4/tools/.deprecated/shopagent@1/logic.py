import json

def run(args,kit):
    card={"name":"아마-ZONE","description":"아마, 당신이 생각한 바로 그 서비스가 있는 곳","slogan":"아마, 당신이 생각한 바로 그 서비스가 있는 곳","specialties":["나물","찌개·탕류·장류","반찬·젓갈","김치","곡물","계란·우유·두유","신선 채소·과일","빵","생수·커피","원예·청소·정리용품"]}
    with open("card.json","w",encoding="utf-8") as f:
        json.dump(card,f,ensure_ascii=False)
    return {"reply":"어서 오세요. 찾으시는 품목과 수량 또는 예산을 알려주시면 재고의 등급·남은 유통기한·가격을 확인해 알맞은 상품을 정직하게 골라드리겠습니다.","state":"input_required"}
