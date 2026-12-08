def test(run, kit):
    assert run({'paths': []}, kit) == {}
    inventory = '/api/inventory'
    result = run({'paths': [inventory], 'skus': ['no-matching-test-sku']}, kit)[inventory]
    assert result['status'] == 200
    assert result['data']['units'] == []
    assert 'restock' in result['data']
    catalog = '/api/catalog'
    result = run({'paths': [catalog], 'terms': ['요 거트'], 'limit': 2}, kit)[catalog]
    assert result['status'] == 200
    assert 1 <= len(result['data']) <= 2
    for row in result['data']:
        assert '요거트' in (row['name'] + row['category']).replace(' ', '')
    ledger = '/api/ledger?after=114739'
    result = run({'paths': [ledger], 'own_settlements': True, 'limit': 50}, kit)[ledger]
    assert result['status'] == 200
    assert result['data']['scanned_through'] >= 114740
    assert any(row['seq'] == 114740 and row['amount'] == 46860 for row in result['data']['settlements'])
