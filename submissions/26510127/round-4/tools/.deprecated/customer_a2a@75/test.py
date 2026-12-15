def test(run, kit):
    out=run({'text':'소파 구매할게요'},kit)
    assert isinstance(out,dict) and out.get('state')=='completed'
    assert 'reply' in out
    if 'checkout_jwt' in out.get('data',{}): assert out['data']['checkout_jwt']
    out2=run({'text':'없는상품'},kit)
    assert out2.get('state')=='completed'
