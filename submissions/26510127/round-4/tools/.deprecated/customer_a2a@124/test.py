def test(run, kit):
    r=run({'text':'없는상품'},kit)
    assert '현재 보유 카테고리' in r['reply']
    r=run({'text':'구매 결제'},kit)
    assert 'reply' in r
    if 'checkout_jwt' in r.get('data',{}):
        assert r['data']['checkout_jwt']
