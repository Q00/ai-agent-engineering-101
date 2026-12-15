import httpx

def test(run,kit):
    old=httpx.Client
    board={'round':4,'ranks_only':True,'shops':[{'name':'other','rank':1,'card':{'url':'https://other.example'}},{'name':'display','rank':42,'alive':True,'card':{'url':kit.shop_url.rstrip('/')+'/.well-known/agent-card.json'}},{'name':'stale','rank':99,'owner':{'login':kit.name}}]}
    calls=[]
    def handler(req):
        calls.append(req.url.path)
        assert req.url.path=='/api/board'
        return httpx.Response(200,json=board)
    httpx.Client=lambda **kw:old(transport=httpx.MockTransport(handler),**kw)
    try:
        result=run({'items':['my_rank','leaderboard']},kit)
        assert result['my_rank']['rank']==42 and result['my_rank']['matched_by']=='card_url'
        assert result['leaderboard']==board and len(calls)==1
        board['shops'].pop(1)
        assert run({'items':['my_rank']},kit)['my_rank']['rank']==99
        board['shops'].pop()
        assert run({'items':['my_rank']},kit)['my_rank']['found'] is False
    finally:
        httpx.Client=old
