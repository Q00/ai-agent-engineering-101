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
