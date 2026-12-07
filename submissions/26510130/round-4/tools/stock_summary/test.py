def test(run, kit):
    assert callable(run)
    class Resp:
        def raise_for_status(self): pass
        def json(self):
            return {'balance': 500000, 'units': [
                {'sku':'fridge','name':'냉장고','cost':400000,'grade':'A','expires_at':None},
                {'sku':'rice','name':'쌀','cost':10000,'grade':'A','expires_at':None}
            ]}
    class HX:
        @staticmethod
        def get(*a, **k): return Resp()
    import logic
    old = logic.httpx.get
    logic.httpx.get = HX.get
    try:
        out = run({}, kit)
        assert out['fresh_cost'] == 10000
        assert out['big_cost'] == 400000
        assert len(out['big_units']) == 1
        assert out['items']['fridge']['fresh'] == 0
    finally:
        logic.httpx.get = old
