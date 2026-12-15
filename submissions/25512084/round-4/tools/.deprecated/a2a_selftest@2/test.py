def test(run,kit):
    g=run.__globals__;base='https://mine.invalid'
    assert g['_endpoint'](base,{'url':base+'/rpc'})==base+'/rpc'
    assert g['_endpoint'](base,{'url':base})==base+'/a2a'
    try:g['_endpoint'](base,{'url':'https://other.invalid/rpc'})
    except ValueError:pass
    else:raise AssertionError('off-host endpoint')
    class K:shop_url=base
    assert 'card_error' in run({'url':'https://other.invalid'},K())
    assert list(g['_texts']({'status':{'message':{'parts':[{'kind':'text','text':'재고'}]}}}))==['재고']
