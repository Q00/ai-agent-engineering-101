def test(run, kit):
    out=run({'text':'없는상품을 보여줘'},kit)
    assert 'reply' in out and 'state' in out
    assert out['state'] in ('completed','input_required')
    if out['state']=='completed' and 'checkout_jwt' in out.get('data',{}):
        assert isinstance(out['data']['checkout_jwt'],str) and out['data']['checkout_jwt']