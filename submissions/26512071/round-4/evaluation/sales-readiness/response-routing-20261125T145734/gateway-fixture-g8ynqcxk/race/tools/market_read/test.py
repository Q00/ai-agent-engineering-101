def test(run, kit):
    result=run({'paths':['//evil.example/x']},kit)
    assert result['results'][0]['error']=='invalid path'
    assert run({'paths':'bad'},kit)['error']=='invalid paths'
    import httpx
    old=httpx.Client
    class R:
        status_code=200
        headers={'content-type':'text/plain'}
        text='문서 — 테스트'
    class C:
        def __init__(self,*a,**k): pass
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def get(self,*a,**k): return R()
    try:
        httpx.Client=C
        x=run({'paths':['/ok']},kit)['results'][0]
        assert x['status']==200 and x['body']=='문서 \\u2014 테스트'
    finally:
        httpx.Client=old
