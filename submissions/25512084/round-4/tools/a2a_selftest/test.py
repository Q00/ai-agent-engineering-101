def test(run,kit):
    g=run.__globals__;p=g['paths'];b='https://same.invalid'
    assert p(b,{'url':b})==[b+'/',b+'/a2a']
    assert p(b,{'url':'/rpc'})[0]==b+'/rpc'
    for outside in ('https://other.invalid/','http://same.invalid/','//other.invalid/'):
        try:p(b,{'url':outside})
        except ValueError:pass
        else:raise AssertionError('unsafe endpoint')
    assert list(g['texts']({'parts':[{'kind':'text','text':'재고'}]}))==['재고']
    assert 'card_error' in run({'url':'https://other.invalid'},kit)
