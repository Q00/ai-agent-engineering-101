def test(run,kit):
    from logic import pool_status
    data='aa'*32
    assert pool_status({'pending':{},'queued':{}},{data})=='clear'
    assert pool_status({'pending':{}},{data})=='unknown'
    assert pool_status({'pending':{'wallet':{'0':{'input':'0x'+data,'value':'0x1'}}},'queued':{}},{data})=='pending'
    assert run({},kit)['mode']=='read-only checkout payment proof'
