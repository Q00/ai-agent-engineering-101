import json
import httpx
from logic import BASE, REPO, lookup

def test(run,kit):
    def handler(req):
        url=str(req.url)
        assert req.method=='GET' and 'authorization' not in req.headers
        if url==REPO+'/git/trees/HEAD?recursive=1':
            return httpx.Response(200,json={'tree':[{'type':'blob','path':'market/server.py'},{'type':'blob','path':'unrelated/x.py'}]})
        if url==REPO+'/contents/market/server.py':
            return httpx.Response(200,text='α: expires\nβ: expires')
        if url==BASE+'/ROUND4.md':
            return httpx.Response(200,text='Round 4')
        assert url==BASE+'/entities/clearing/.well-known/agent-card.json'
        return httpx.Response(200,json={'name':'정산소'})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert lookup({'entity':'source_tree'},c)['text']=='market/server.py'
        a=lookup({'entity':'source','path':'market/server.py','find':'expires'},c)
        b=lookup({'entity':'source','path':'market/server.py','find':'expires','offset':a['next_offset']},c)
        assert a['found'] and b['found'] and b['match_offset']>a['match_offset']
        assert lookup({'entity':'source','path':'market/../server.py'},c)['error']=='invalid_source_path'
        assert lookup({'entity':'source','path':'market/%2fserver.py'},c)['error']=='invalid_source_path'
        assert json.loads(lookup({'entity':'clearing'},c)['text'])['name']=='정산소'
        assert lookup({'entity':'docs'},c)['text']=='Round 4'
    assert run({'offset':True},kit)['error']=='invalid_arguments'
