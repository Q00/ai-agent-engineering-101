def test(run,kit):
    g=run.__globals__;p=g['paths'];b='https://same.invalid'
    assert p(b,{'url':b})==[b+'/',b+'/a2a']
    assert p(b,{'url':'/rpc'})[0]==b+'/rpc'
    try:p(b,{'url':'https://other.invalid/'})
    except ValueError:pass
    else:raise AssertionError('off-host')
    assert list(g['texts']({'parts':[{'kind':'text','text':'재고'}]}))==['재고']
