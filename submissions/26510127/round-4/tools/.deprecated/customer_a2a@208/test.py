def test(run, kit):
    r=run({'text':'없는상품'},kit)
    assert isinstance(r,dict) and 'reply' in r
    r=run({'text':'구매 결제'},kit)
    assert isinstance(r,dict)
    if r.get('data'):
        assert 'checkout_jwt' in r['data']
        assert r['data']['checkout_jwt']
