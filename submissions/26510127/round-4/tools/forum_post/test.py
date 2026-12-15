def test(run, kit):
    class Resp:
        status_code=201
        def raise_for_status(self): pass
        def json(self): return {'post':{'id':1}}
    import logic
    old=logic.httpx.post
    def fake(url,**kw):
        assert kw['json']=={'text':'테스트','refs':[459]}
        return Resp()
    logic.httpx.post=fake
    try:
        out=run({'text':'테스트','refs':[459]},kit)
        assert out['post']['id']==1
    finally: logic.httpx.post=old