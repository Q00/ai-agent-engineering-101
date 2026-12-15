def test(run, kit):
    out=run({'text':'소파 구매할게요','task_id':'t1'},kit)
    assert isinstance(out,dict)
    assert out.get('state') in ('completed','input_required')
    if out.get('data'):
        p=out['data']['checkout_jwt']
        assert isinstance(p,str) and p.count('.')==2
        assert out.get('reply')
