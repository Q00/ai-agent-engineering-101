def test(run, kit):
    r=run({'sku':'G012bf967','qty':1},kit)
    assert 'quote_response' in r or 'result' in r or 'error' in r
