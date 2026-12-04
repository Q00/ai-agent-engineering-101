def test(run,kit):
    import httpx
    old=httpx.post
    class R:
        status_code=200
        def json(self): return {'jsonrpc':'2.0','result':{'status':{'state':'input_required'}}}
    def post(url,**kw):
        assert kw['headers']['A2A-Version']=='1.0'
        assert kw['json']['method']=='SendMessage'
        assert kw['json']['params']['message']['role']=='ROLE_USER'
        return R()
    httpx.post=post
    try:
        out=run({},kit)
        assert out['status']==200 and 'result' in out['response']
    finally: httpx.post=old
