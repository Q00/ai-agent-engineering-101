def test(run,kit):
    f=run.__globals__['allowed']; L=run.__globals__['L']
    base=dict(sku='a',window=1,trial=False,sold=False,now=100,balance=3000000,stock=0,day=0,win=0,total=1000,goods=1000)
    assert f([],**base)
    assert not f([{'sku':'a','window':1,'status':'paying'}],**base)
    assert not f([],**dict(base,balance=L['balance_floor']))
    assert not f([],**dict(base,win=L['window_buy_max']))
    assert not f([{'sku':'a','window':0,'trial':True,'status':'success','total':1000}],**dict(base,trial=True))
    assert f([{'sku':'a','window':0,'trial':True,'status':'success','total':1000}],**dict(base,trial=True,sold=True))
    assert {'limits.json','restock_log.jsonl'} <= set(run.__code__.co_consts)
    assert 'rpc-testnet.maroo.io' in run.__code__.co_consts
