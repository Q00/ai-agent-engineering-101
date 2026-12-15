def test(run, kit):
    o = run({'_sugt': 1}, kit)
    assert '[추천] 식빵 (B등급, 3,600원)' in o['with'], o
    assert o['with'].split('\n')[-1].startswith('결제는'), o
    assert o['none'], o
    s = run({'_silt': 1}, kit)
    assert s['sil'] == {'reply': ' ', 'state': 'completed'}, s
    assert s['off'] and s['co'] and s['ops'], s
    r = run({'text': '쌀 있나요?', 'claimed_from': '시험'}, kit)
    assert isinstance(r, dict), r