def test(run, kit):
    out=run({'text':'소파 구매할게'}, kit)
    assert isinstance(out,dict)
    assert 'reply' in out
    if 'checkout_jwt' in out.get('data',{}):
        p=out['data']['checkout_jwt']
        assert p
