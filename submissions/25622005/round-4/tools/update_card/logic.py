import json

def run(args, kit):
    card={
      'name':kit.name,
      'description':'주문 가능한 재고만 판매합니다. 상품 SKU, 시장 인증서의 등급과 단위, 가격을 checkout 전에 그대로 안내합니다.',
      'version':'1.0',
      'provider':{'organization':'soonyshop'},
      'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A/ACP','protocolVersion':'1'}],
      'capabilities':{'streaming':False,'pushNotifications':False},
      'policies':{
        'grades':'시장 인증서에 기재된 등급만 표시하며 임의로 상향하지 않습니다.',
        'warranty':'checkout에 명시한 warranty_hours 범위에서만 보증합니다.',
        'refund':'주문·원 송금인과 거래를 확인한 경우에만 정책과 한도 내에서 1회 환불합니다.',
        'availability':'재고가 확인된 SKU만 판매하며 품절 상품은 약속하지 않습니다.'
      }
    }
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'ok':True,'card':card}
