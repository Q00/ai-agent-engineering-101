def test(run, kit):
    kit.testing=True
    out=run({'text':'없는상품'},kit)
    assert isinstance(out,dict)
    assert 'reply' in out
    out=run({'text':'소파 결제'},kit)
    if 'data' in out:
        jwt=out['data']['checkout_jwt']
        assert isinstance(jwt,str) and jwt.count('.')==2
        assert 'checkout_jwt' in out['data']
