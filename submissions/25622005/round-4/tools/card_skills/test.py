import json

def test(run,kit):
    x=[{'id':'customer_handler','name':'고객 응대','description':'재고 문의와 명확한 구매 요청 처리','tags':['재고','가격','checkout'],'examples':['생수는 얼마예요?','계란 B급 주문할게요']}]
    r=run({'skills':x},kit)
    assert r['ok'] and r['skills'][0]['id']=='customer_handler'
