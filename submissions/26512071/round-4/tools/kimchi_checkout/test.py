def test(run, kit):
    class K:
        testing=False
        def __getattr__(self,n): raise AssertionError('dependency called: '+n)
    r=run({'sku':'G02f9f99c','qty':1,'quote':{}},K())
    assert r=={'state':'REJECTED','reason':'inventory_unverified_checkout_disabled'}
