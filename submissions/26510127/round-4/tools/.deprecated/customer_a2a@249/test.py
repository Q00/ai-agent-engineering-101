def test(run, kit):
    out=run({'text':'소파 구매할게요'},kit)
    assert isinstance(out,dict)
    assert out.get('state') in ('completed','input_required')
    if out.get('data'):
        assert 'checkout_jwt' in out['data']
