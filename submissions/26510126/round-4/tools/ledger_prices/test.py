def test(run,kit):
    import httpx,json
    with open('test_prices.json','w') as f: json.dump({'_urgent_units':{'u1':1}},f)
    class R:
        def __init__(s,rows): s.rows=rows
        def raise_for_status(s): pass
        def json(s): return s.rows
    calls=[]
    def fake(url,params=None,timeout=None):
        calls.append(params['after'])
        if params['after']==0:
            return R([{'seq':1,'kind':'settle','data':{'sku':'x','grade':'A','amount':100}},{'seq':2,'kind':'order','data':{}},{'seq':3,'kind':'settle','data':{'sku':'x','grade':'A','amount':300}},{'seq':4,'kind':'settle','data':{'sku':'x','grade':'B','amount':200}}])
        return R([])
    old=httpx.get; httpx.get=fake
    try:
        x=run({'after':0},kit)
        p=json.load(open('test_prices.json'))
        assert x['groups']==2 and p['x']['A']['price']==200 and p['x']['B']['price']==200
        assert p['_urgent_units']=={'u1':1}
    finally:
        httpx.get=old
