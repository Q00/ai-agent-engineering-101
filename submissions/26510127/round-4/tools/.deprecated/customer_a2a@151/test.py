def test(run,kit):
    a=run({'text':'소파 결제할게요'},kit)
    assert a['state']=='completed'
    assert isinstance(a.get('data',{}).get('checkout_jwt'),str) and a['data']['checkout_jwt']
    b=run({'text':'소파 얼마인가요'},kit)
    assert b['state']=='input_required'
    assert '마감 정리 세일가' in b['reply']