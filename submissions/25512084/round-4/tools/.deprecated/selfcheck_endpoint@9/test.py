def test(run,kit):
    import httpx, json
    probe=run.__globals__['probe']; host=run.__globals__['HOST']; root='https://'+host
    calls=[]
    def handler(req):
        calls.append((req.method,req.url.path))
        if req.method=='GET': return httpx.Response(200,json={'name':'test','url':root+'/a2a'})
        assert json.loads(req.content)['method']=='message/send'
        return httpx.Response(200,json={'result':{'status':'ok'}})
    assert probe({'url':root},kit,httpx.MockTransport(handler))['ok']
    assert calls==[('GET','/.well-known/agent-card.json'),('POST','/a2a')]
    assert not probe({'url':'https://example.com'},kit,httpx.MockTransport(handler))['ok']
    assert len(calls)==2
