def test(run,kit):
    import httpx,io,json
    from unittest.mock import patch
    units=[{'sku':'a','name':'햅쌀 백미 5kg','grade':'B','cost':1000,'unit':'u1','expires_at':2000000000},{'sku':'b','name':'햅쌀 백미 2kg','grade':'A','cost':1000,'unit':'u2','expires_at':2000000000},{'sku':'c','name':'삼성 냉장고','grade':'A','cost':1000,'unit':'u3'}]
    prices={x['sku']:{'price':5000,'grain':x['sku']!='c','by_grade':{x['grade']:{'price':4000}}} for x in units}
    class R:
        def raise_for_status(self): pass
        def json(self): return {'units':units}
    def get(url,**kw): assert url.startswith('https://market.ourolabs.ai/'); return R()
    def op(path,mode='r',**kw):
        assert path in ['prices.json','customers.json','missing.jsonl']
        if path=='prices.json': return io.StringIO(json.dumps(prices))
        if mode=='r': raise FileNotFoundError()
        return io.StringIO()
    with patch.object(httpx,'get',get),patch('builtins.open',op):
        a=run({'text':'백미 5kg 주세요'},kit); assert a['data']['options'][0]['price']==4000 and len(a['data']['options'])==2 and '4,000원' in a['reply'].split('.')[0]
        b=run({'text':'냉장고 있나요'},kit); assert b['data']['options'][0]['item']=='c'
        assert 'data' not in run({'text':'삼성 에어컨 있나요'},kit)
        assert 'data' not in run({'text':'5kg 있나요'},kit)
