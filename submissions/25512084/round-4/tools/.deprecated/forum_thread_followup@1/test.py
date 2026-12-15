def test(run,kit):
    f=run.__globals__['scan']
    got=f(lambda c:[{'id':20,'thread':None},{'id':21,'thread':20,'text':'구매 문의'},{'id':22,'thread':19}],{20},1)
    assert got['complete'] and len(got['found'])==1 and [x['id'] for x in got['replies']]==[21]
    assert f(lambda c:[],{20},1)['complete']
    assert not f(lambda c:[{'id':x} for x in range(20,120)],{20},1)['complete']