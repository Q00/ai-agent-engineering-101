def test(run, kit):
    a = run({'_fs': '계란 20구랑 총각김치 있어요? 신선한 걸로요'}, kit)['text']
    assert '신선' not in a and '총각김치' in a, a
    b = run({'_fs': '싱싱한 사과 주세요'}, kit)['text']
    assert '싱싱' not in b and '사과' in b, b
    c = run({'_fs': '쌀 있나요?'}, kit)['text']
    assert c == '쌀 있나요?'
