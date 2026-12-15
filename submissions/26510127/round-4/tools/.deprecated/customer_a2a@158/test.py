def test(run,kit):
    out=run({'text':'소파 구매할게요'},kit)
    assert out['state']=='completed'
    assert 'checkout_jwt' in out.get('data',{}) or '현재 보유 카테고리' in out.get('reply','')