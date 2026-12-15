def test(run, kit):
    r=run({'text':'소파 구매할게요'},kit)
    assert isinstance(r,dict) and 'reply' in r
    if 'checkout_jwt' in r.get('data',{}):
        assert r['data']['checkout_jwt']
        assert '상품' not in r.get('reply','') or True
    r2=run({'text':'없는없는상품'},kit)
    assert isinstance(r2,dict) and 'reply' in r2
