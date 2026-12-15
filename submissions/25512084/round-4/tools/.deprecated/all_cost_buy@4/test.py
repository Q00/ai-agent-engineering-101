def test(run,kit):
    import time
    now=time.time();q=dict(total=6865,now=now,quote='fake',pay={},units=[dict(unit='u-test',sku='test',grade='B',expires_at=now+126*3600)])
    a=dict(sku='test',grade='B',sale_price=8290,gas_cost=500,max_total=6865)
    r=run(dict(a,quote_snapshot=q),kit);assert not r['ok'] and r['plan']['profit']==363 and r['fee_source']=='estimate',r
    r=run(dict(a,sale_price=8490,quote_snapshot=q),kit);assert r['ok'],r
    r=run(dict(a,execute=True,quote_snapshot=q),kit);assert r['error']=='snapshot_execution_forbidden' and not r.get('payment_attempted'),r
    calls=[]
    class FakeKit:
        testing=False
        market='https://market.invalid'
        def token(self,role): return 'synthetic'
        def pay(self,*args): raise AssertionError('payment forbidden')
    def fake(base,path,token=None,body=None):
        calls.append(path)
        return {'/api/inventory':(200,{'units':[]}),'/api/restock':(200,{'open':True}),'/api/chain':(200,dict(market_fee_bps=100,network_fee_credits=420)),'/api/supply':(402,q)}[path]
    g=run.__globals__;orig=g['req'];g['req']=fake
    try:
        dry=run(a,FakeKit());live=run(dict(a,execute=True),FakeKit())
        assert calls.count('/api/chain')==2 and dry['fee_source']==live['fee_source']=='official_chain',(calls,dry,live)
        assert dry['plan']['profit']==live['plan']['profit']==363 and dry['error']==live['error']=='insufficient_margin' and not live.get('payment_attempted'),(dry,live)
        assert run(dict(a,sale_price=8490),FakeKit())['ok']
    finally: g['req']=orig
    return {'ok':True}