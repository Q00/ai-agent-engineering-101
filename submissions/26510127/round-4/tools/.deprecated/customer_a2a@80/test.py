def test(run,kit):
    assert kit.testing
    out=run({'text':'커튼 구매할게요'},kit)
    assert isinstance(out,dict) and 'reply' in out
    assert isinstance(out.get('data',{}).get('checkout_jwt'),str)
    out2=run({'text':'없는상품 구매'},kit)
    assert 'checkout_jwt' not in out2.get('data',{})