def test(run, kit):
    r = run({}, kit)
    for k in ('ok', 'card_ok', 'latency_ms', 'reply', 'state', 'jwt', 'flags', 'errors'):
        assert k in r, k
    assert r['ok'] is True
    assert r['jwt']['item'] == 'G0213a185'
    assert r['flags'] == [], r['flags']
    g = run.__globals__
    bad = g['check_payload']({'item': 'ramen', 'price': 1.5, 'task': '', 'iat': 0, 'claim': 'D', 'warranty_hours': 99}, 1795524912)
    for f in ('item_not_sku', 'price_not_int', 'task_bad', 'iat_off', 'unit_missing', 'claim_bad', 'warranty_bad'):
        assert f in bad, f
    assert g['find_endpoint']({'url': 'https://x/a2a'}) == 'https://x/a2a'
    assert g['find_endpoint']({}) is None
    assert g['parse_result'](None)['state'] is None
