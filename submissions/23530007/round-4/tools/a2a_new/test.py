def test(run, kit):
    for t in ['쌀 있나요?', '사과랑 계란, 김치 주세요']:
        r = run({'text': t, 'data': {}, 'claimed_from': '시험손님v13'}, kit)
        assert isinstance(r, dict) and (r.get('reply') or r.get('defer')), (t, r)
        assert 'Traceback' not in str(r.get('reply'))
