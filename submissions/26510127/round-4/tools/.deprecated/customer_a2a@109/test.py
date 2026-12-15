def test(run, kit):
    out=run({'text':'소파 결제할게요'},kit)
    assert isinstance(out,dict)
    assert 'reply' in out
    if 'data' in out:
        assert 'checkout_jwt' in out['data']