def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {"post":{"id":1}}
    import logic
    old=logic.httpx.post
    def fake(url,**kw):
        assert url.endswith('/api/forum')
        assert kw['json']['text']=='테스트'
        assert kw['headers']['authorization'].startswith('Bearer ')
        return Resp()
    logic.httpx.post=fake
    try:
        out=run({'text':'테스트'},kit)
        assert out['post']['id']==1
    finally: logic.httpx.post=old
