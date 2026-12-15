def test(run,kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert out.get('state')=='completed' and out.get('reply')
    if 'data' in out: assert out['data'].get('checkout_jwt')