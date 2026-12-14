def test(run, kit):
    samples = [
        {'in': '우유 있나요?', 'out': '죄송합니다. 현재 우유 재고가 없습니다.'},
        {'in': '고구마스틱 1개 결제서 주세요', 'out': '결제서를 발급해 드렸습니다.', 'data': {'checkout_jwt': 'abc'}},
        {'in': '계란 1개 살게요', 'out': '네, 확인해 보겠습니다.'},
        {'in': '1000원에 주세요', 'out': '그 가격에는 판매가 어렵습니다.'}
    ]
    res = run({'sample_logs': samples}, kit)
    assert res['ok'] is True
    assert res['analyzed'] == 4
    assert res['checkout_issued'] == 1
    assert res['reasons']['out_of_stock'] == 1
    assert res['reasons']['buy_intent_no_checkout'] == 1
    assert res['reasons']['price_rejected'] == 1
