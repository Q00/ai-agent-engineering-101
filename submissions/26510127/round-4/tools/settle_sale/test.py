def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'testing': True}
    import logic
    old = logic.httpx.post
    logic.httpx.post = lambda *a, **k: Resp()
    try:
        out = run({'order': {}, 'checkout_jwt': 'x', 'checkout_mandate': {}, 'payment_mandate': {}}, kit)
        assert out['testing'] is True
    finally:
        logic.httpx.post = old
