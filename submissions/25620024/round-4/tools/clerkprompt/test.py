def test(run, kit):
    g = run.__globals__
    assert '{who}' in g['SYSTEM'] and 'JSON' in g['SYSTEM'] and 'pick' in g['SYSTEM'] and 'missing' in g['SYSTEM']
    assert g['SYSTEM'].format(who='점장1')
    r = run({}, kit)
    assert len(r['managers']) >= 2 and all(m['port'] in (9001, 9002) for m in r['managers'])
    assert '명시한 조건을 충족' in g['SYSTEM'] and '손님이 동의한 뒤' in g['SYSTEM'] and '하나로 고른다' in g['SYSTEM']
