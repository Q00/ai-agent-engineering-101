def test(run, kit):
    kit.testing=True
    out=run({'text':'없는상품 구매','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in out
    out=run({'text':'결제','data':{},'claimed_from':'','task_id':'t2','context_id':'c','history':[]},kit)
    if out.get('data'):
        p=out['data']['checkout_jwt']; assert isinstance(p,str) and p
        assert out.get('state')=='completed'
