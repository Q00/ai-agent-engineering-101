def test(run, kit):
    cases = [
        ('사과 한 봉 있나요', 'none'),
        ('쌀이 있을까요', 'rice'),
        ('안녕하세요', 'list'),
        ('쌈채소 100에 살게요', 'no_sign'),
    ]
    for text, expect in cases:
        out = run({'text': text}, kit)
        assert isinstance(out, dict) and 'reply' in out, text
        assert '원가' not in out['reply'] and '하한' not in out['reply'], text
    return True
