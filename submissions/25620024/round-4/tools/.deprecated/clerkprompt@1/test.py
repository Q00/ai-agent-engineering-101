def test(run, kit):
    g = run.__globals__
    assert '{who}' in g['SYSTEM'] and 'JSON' in g['SYSTEM'] and 'pick' in g['SYSTEM'] and 'missing' in g['SYSTEM']
    assert g['SYSTEM'].format(who='점장1')                                        # the braces of the JSON example are escaped
    r = run({}, kit)
    assert len(r['managers']) >= 2 and all(m['port'] in (9001, 9002) for m in r['managers'])
