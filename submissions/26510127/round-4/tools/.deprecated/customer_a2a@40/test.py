def test(run, kit):
    kit.testing=True
    out=run({'text':'소파 구매할게요'},kit)
    assert isinstance(out,dict)
    assert out.get('state') in ('completed','input_required')
    if out.get('data'):
        j=out['data']['checkout_jwt']
        assert isinstance(j,str) and len(j.split('.'))==3
        assert out.get('reply')
