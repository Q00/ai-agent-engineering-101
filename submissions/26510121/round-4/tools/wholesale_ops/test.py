def test(run, kit):
    import sys
    from types import SimpleNamespace
    calls = []
    def get(url, **kwargs):
        calls.append(url)
        return SimpleNamespace(status_code=200, is_success=True,
                               json=lambda:{'round':4, 'now':100, 'opens_at':80, 'closes_at':260, 'open':True})
    sys.modules['httpx'] = SimpleNamespace(get=get, HTTPError=OSError)
    import shop.wholesale as wholesale
    old_store = wholesale.prepare_store
    wholesale.prepare_store = lambda:SimpleNamespace(pending_supply_operation=lambda *args:None)
    fixture = SimpleNamespace(market='https://offline.invalid', name='fixture')
    try:
        assert run({'op':'restock'}, fixture)['body']['round'] == 4
        assert run({'op':'fill_assortment', 'opens_at':10}, fixture)['action'] == 'closed'
        assert run({'op':'reconcile_supply'}, fixture)['action'] == 'no_pending_supply'
        assert run({'op':'public_offer'}, fixture)['action'] == 'invalid_offer_request'
    finally:
        wholesale.prepare_store = old_store
    assert calls == ['https://offline.invalid/api/restock'] * 2
