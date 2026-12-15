import json

def run(args, kit):
    card={"name":kit.name,"description":"정직한 생활용품 상점. 재고와 실제 등급을 안내하고, 원가 이상 가격으로 판매합니다.","sales_policy":{"how_to_buy":"A2A로 SKU와 가격을 문의하면 재고·실제 등급·정가·원가를 확인한 뒤 서명된 checkout_jwt를 전달합니다.","honest_grade":"판매 시점 inventory의 실제 현재 등급만 안내합니다.","fault_notice":"새 상품도 내부 부품의 작은 결함 가능성이 있음을 판매 전에 고지합니다.","refund":"판매 상품이 ledger에 broken으로 기록되면 고객에게 판매 당시 전액을 shop wallet에서 환불하고 알립니다.","pricing":"원가 이하로 판매하지 않습니다."},"contact":"A2A endpoint 제공 카드 참조"}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {"ok":True,"card":card}
