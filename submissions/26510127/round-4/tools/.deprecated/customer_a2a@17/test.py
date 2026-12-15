def test(run,kit):
    r=run({'text':'소파 사고 싶어요'},kit)
    assert '소파' in r['reply'] or '카테고리' in r['reply']
    r=run({'text':'소파 결제할게요'},kit)
    assert 'data' in r and 'checkout_jwt' in r['data']