def test(run, kit):
    import httpx
    old=httpx.get
    class Resp:
        def __init__(self, units): self.units=units
        def raise_for_status(self): pass
        def json(self): return {'units':self.units}
    try:
        httpx.get=lambda *a,**k: Resp([{'sku':'ABC'},{'sku':'ABC'}])
        r=run({'data':{'sku':'ABC','quantity':2}},kit)
        assert r['data']['available_units']==2 and r['state']=='completed'
        httpx.get=lambda *a,**k: Resp([])
        r=run({'data':{'sku':'ABC','quantity':1}},kit)
        assert r['data']['available_units']==0 and '충족하지 못' in r['reply']
        assert run({'text':'상품 있나요?'},kit)['state']=='input_required'
        assert run({'data':{'sku':'ABC'}},kit)['state']=='input_required'
        assert run({'data':['bad']},kit)['state']=='input_required'
        assert run({'data':{'sku':'ABC','quantity':True}},kit)['state']=='input_required'
        def fail(*a,**k): raise RuntimeError('offline')
        httpx.get=fail
        assert '확인할 수 없습니다' in run({'data':{'sku':'ABC','quantity':1}},kit)['reply']
    finally:
        httpx.get=old
