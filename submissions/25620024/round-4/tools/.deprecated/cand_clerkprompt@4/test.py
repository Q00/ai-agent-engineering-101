def test(run, kit):
    g = run.__globals__
    s = g['SYSTEM']
    assert '{who}' in s and 'JSON' in s and 'pick' in s and 'missing' in s
    assert '직전 품절 답변' in s and '마지막 메시지' in s and '다시 확인을 요청할 때만' in s
    assert s.format(who='점장1')
    r = run({}, kit)
    assert r['ok'] and len(r['managers']) >= 2
    assert r['prompt_chars'] == len(s)
