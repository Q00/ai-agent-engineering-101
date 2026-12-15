def test(run, kit):
    out=run({'text':'소파 결제해 주세요','task_id':'t1'},kit)
    assert isinstance(out,dict)
    assert 'data' in out and 'checkout_jwt' in out['data']
    assert out['reply']
