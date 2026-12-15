def test(run,kit):
    r=run({},kit)
    assert isinstance(r,dict) and 'ok' in r
    if r.get('ok'):
        assert isinstance(r['balance_wei'],int) and r['balance_wei']>=0
        assert isinstance(r['credit_wei'],int) and r['credit_wei']>0
    return True
