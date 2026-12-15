def test(run,kit):
    out=run({'text':'소파 구매할게요'},kit)
    assert isinstance(out,dict) and 'reply' in out
    if 'data' in out:
        assert 'checkout_jwt' in out['data']
    out2=run({'text':'없는상품'},kit)
    assert isinstance(out2,dict) and 'reply' in out2