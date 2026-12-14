def test(run, kit):
    s = run.__globals__['SYSTEM']
    assert '{who}' in s and 'JSON' in s and 'pick' in s and 'missing' in s
    assert '직전 품절 답변' in s and '다시 확인을 요청할 때만' in s
    assert '명시적 제외 조건' in s and '상품 유형과 보관 방식' in s and '별도로 요청한 다른 품목' in s
    assert s.format(who='점장1')
    r = run({}, kit)
    assert r['ok'] and len(r['managers']) >= 2 and r['prompt_chars'] == len(s)
