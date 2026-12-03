def test(run, kit):
    assert run({'paths': []}, kit) == {}
    path = '/api/inventory'
    result = run({'paths': [path], 'skus': ['no-matching-test-sku']}, kit)[path]
    assert result['status'] == 200
    assert result['data']['units'] == []
    assert 'restock' in result['data']
