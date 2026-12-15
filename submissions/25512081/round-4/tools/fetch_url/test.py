def test(run, kit):
    r = run({'url': kit.market + '/api/market-key'}, kit)
    assert r['status'] == 200 and 'text' in r
    r2 = run({'url': kit.market + '/api/market-key', 'find': 'pubkey'}, kit)
    assert r2['count'] >= 1
    r3 = run({'url': 'https://example.com'}, kit)
    assert 'error' in r3
