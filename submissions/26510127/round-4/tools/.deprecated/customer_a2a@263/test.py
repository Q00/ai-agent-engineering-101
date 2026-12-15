def test(run,kit):
    assert kit.testing
    o=run({'text':'없는상품'},kit)
    assert o['state']=='completed' and 'reply' in o
    o=run({'text':'결제'},kit)
    assert o['state'] in ('completed','input_required')
    if o.get('data') is not None:
        assert 'checkout_jwt' in o['data']