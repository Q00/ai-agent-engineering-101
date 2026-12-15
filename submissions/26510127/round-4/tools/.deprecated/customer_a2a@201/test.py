def test(run, kit):
    out=run({'text':'소파 보여줘'},kit)
    assert isinstance(out,dict)
    assert 'reply' in out
    out2=run({'text':'소파 구매 동의'},kit)
    assert isinstance(out2,dict)
    if out2.get('data'):
        p=out2['data'].get('checkout_jwt')
        assert p
