def test(run,kit):
    a=run({'text':'소파 사고 싶어요'},kit)
    assert '마감 정리 세일' in a['reply']
    b=run({'text':'소파 결제할게요'},kit)
    assert b['state']=='completed'
    assert b.get('data',{}).get('checkout_jwt')