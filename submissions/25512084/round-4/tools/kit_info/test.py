def test(run,kit):
    x=run({},kit)
    assert x['name'] and 'shop_url' in x and x['address'].startswith('0x')
    assert isinstance(x['checks'],list)
