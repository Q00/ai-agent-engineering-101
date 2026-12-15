def test(run,kit):
    kit.testing=True
    r=run({'text':'없는상품','data':{},'history':[]},kit)
    assert 'reply' in r
    r=run({'text':'소파 구매할게요','data':{},'history':[]},kit)
    if 'checkout_jwt' in r.get('data',{}):
        assert r['data']['checkout_jwt']
        assert 'shop_url' in r['data']['checkout_jwt'] or isinstance(r['data']['checkout_jwt'],str)