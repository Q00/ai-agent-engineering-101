def test(run, kit):
    out=run({'text':'소파 결제할게요'},kit)
    assert isinstance(out,dict)
    assert 'state' in out
    if out.get('data'):
        assert 'checkout_jwt' in out['data']
    out2=run({'text':'없는상품'},kit)
    assert isinstance(out2,dict)
