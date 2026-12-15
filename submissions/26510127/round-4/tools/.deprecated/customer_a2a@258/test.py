def test(run,kit):
    x=run({'text':'소파 결제할게요'},kit)
    assert isinstance(x,dict) and x.get('state') in ('completed','input_required')
    if 'checkout_jwt' in x.get('data',{}):
        assert x['data']['checkout_jwt']
    y=run({'text':'없는상품'},kit)
    assert 'reply' in y