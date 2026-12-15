def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'ok': True}
    import logic
    logic.httpx.get = lambda *a, **k: R()
    assert run({'url':'https://market.ourolabs.ai/.well-known/agent-card.json'}, kit)['ok'] is True