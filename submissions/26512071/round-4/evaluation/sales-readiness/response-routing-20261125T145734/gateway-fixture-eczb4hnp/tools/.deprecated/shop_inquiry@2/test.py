def test(run, kit):
    assert run({'text':'환불 요청'}, kit) == {'defer':True}
    assert run({'text':'checkout'}, kit) == {'defer':True}
    assert run({'text':42}, kit) == {'defer':True}
    import httpx
    old = httpx.get
    class R:
        status_code = 200
        def json(self): return {'units': []}
    try:
        httpx.get = lambda *a, **kw: R()
        r = run({'text':'살림용품을 찾습니다'}, kit)
        assert r['state'] == 'input_required' and '재고가 없습니다' in r['reply']
        R.json = lambda self: {'units':[{'unit':'u'}]}
        assert run({'text':'살림용품'}, kit) == {'defer':True}
    finally:
        httpx.get = old
