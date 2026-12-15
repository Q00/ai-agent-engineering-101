def test(run, kit):
    f = run.__globals__['is_fail']
    for s in ['가게 지갑 서명이 아니라고 떠서 결제하지 않았습니다', '이 가게 지갑 서명이 아니다라며 거절됐습니다. 송금은 안 됐습니다', '결제 안 됐어요, 주문서 다시 주세요', '주문서 검증 실패라고 나와요', 'checkout rejected']:
        assert f(s), s
    for s in ['쌀 있나요?', '돈을 보냈는데 물건을 못 받았어요 결제 오류', '환불해 주세요 결제 거절', '서명된 결제 영수증과 함께 계란 주세요']:
        assert not f(s), s
    r = run({'text': '가게 지갑 서명이 아니라고 떠서 결제하지 않았습니다', 'data': {}, 'claimed_from': 'tst-x', '_last': {}, '_nx': {}}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
    r2 = run({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'tst-y', '_last': {}, '_nx': {}}, kit)
    assert isinstance(r2, dict) and (r2.get('reply') or r2.get('defer') is not None), r2
