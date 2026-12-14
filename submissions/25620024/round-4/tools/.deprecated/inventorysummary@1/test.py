def test(run, kit):
    summarize = run.__globals__['summarize']
    units = [{'sku': 'a', 'name': '계란', 'expires_at': 200}, {'sku': 'a', 'name': '계란', 'expires_at': 300}, {'sku': 'b', 'name': '사과', 'expires_at': 100}]
    result = summarize(units, 100)
    assert result['sku_count'] == 1
    assert result['items'][0]['units'] == 2