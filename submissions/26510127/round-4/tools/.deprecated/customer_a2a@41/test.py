def test(run, kit):
    out=run({'text':'소파 구매할게요','task_id':'t1'},kit)
    assert isinstance(out,dict)
    assert 'state' in out
    if out.get('data'):
        jwt=out['data'].get('checkout_jwt')
        assert jwt and isinstance(jwt,str)
        assert out.get('reply')
