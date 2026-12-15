def test(run, kit):
    class R:
        headers={'content-type':'text/markdown'}
        text='# rules'
        def raise_for_status(self): pass
        def json(self): raise ValueError('not json')
    import logic
    logic.httpx.get=lambda *a,**k:R()
    assert run({'url':'https://market.ourolabs.ai/ROUND4.md'},kit)['text']=='# rules'