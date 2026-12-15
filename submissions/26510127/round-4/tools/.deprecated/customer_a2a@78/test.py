def test(run, kit):
    kit.testing=True
    out=run({'text':'소파 있나요?','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict) and 'reply' in out
    assert '마감 정리 세일' in out['reply'] or '카테고리' in out['reply']
    out2=run({'text':'소파 결제할게요','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    if 'checkout_jwt' in out2.get('data',{}):
        assert out2['data']['checkout_jwt']
        assert 'credits' in out2['reply']