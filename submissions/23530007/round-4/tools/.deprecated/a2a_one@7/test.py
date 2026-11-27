def test(run, kit):
    g = run.__globals__
    f = g['is_fail']
    for t in ['안내만 받고 결제는 하지 않았어요. 두부 있나요?', '주문서 검증 부탁드립니다. 계란 있나요?', '지난번 다른 가게에서 결제가 실패했어요. 여기 쌀 있나요?']:
        assert not f(t, True), t
    assert f('결제가 실패했어요', True)
    assert f('서명 검증 실패라고 나옵니다', True)
    assert not f('결제가 실패했어요', False)
    assert not f('결제가 실패했는데 돈은 보냈어요 환불', True)
    cs = [{'sku': 'G1', 'name': '계란'}, {'sku': 'G2', 'name': '우유'}, {'sku': 'G3', 'name': '두부'}]
    d = g['_one']({}, cs[0], cs)
    assert len(d['checkouts']) == 3 and d['sku'] == 'G1'
    m = g['_missing']('김치랑 두부랑 대파 있어요?', '1) 김치 2) 두부', [])
    assert m == ['대파'], m
    assert g['_missing']('김치찌개 끓이려고요, 김치랑 두부 있어요?', '1번 포기김치 2번 국산콩 두부', []) == []
    assert g['_missing']('계란하고 우유 주세요', '계란 우유', []) == []
    assert g['_missing']('달걀하고 우유 주세요', '계란 우유', []) == []
    assert g['_missing']('1번이랑 3번 주세요', '', []) == []
    assert g['_reissue']({'_last': {}}, kit, 'x', '결제가 실패했어요', 0) is None
