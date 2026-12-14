def test(run, kit):
    s = run.__globals__['SYSTEM']
    assert '{who}' in s and 'JSON' in s and 'pick' in s and 'missing' in s
    assert '상품 DB' in s and '생육' in s and '확인되지 않는' in s
    assert '별도로 요청한 다른 품목' in s
    assert s.format(who='점장1')
    r = run({}, kit)
    assert r['ok'] and len(r['managers']) >= 2 and r['prompt_chars'] == len(s)
