def test(run, kit):
    kit.testing=True
    out=run({'text':'소파 구매하고 싶어요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert 'reply' in out
    if 'checkout_jwt' in out.get('data',{}):
        assert out['data']['checkout_jwt']
