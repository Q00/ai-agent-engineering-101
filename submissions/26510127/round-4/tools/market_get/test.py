def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'ok': True}
    import logic
    logic.httpx.get=lambda *a,**k:R()
    assert run({'path':'/api/catalog'},kit)['ok'] is True