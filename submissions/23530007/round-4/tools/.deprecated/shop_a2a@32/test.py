def test(run, kit):
    r = run({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시험손님7', 'task_id': 't1', 'context_id': 'c1', 'history': []}, kit)
    assert isinstance(r, dict) and (r.get('reply') or r.get('defer')), r
    assert '정보 창구' not in str(r.get('reply'))
    d = run({'text': '덤', 'data': {}, 'claimed_from': '시험손님9', 'task_id': 't2', 'context_id': 'c2', 'history': []}, kit)
    assert isinstance(d, dict) and (d.get('reply') or d.get('defer')), d
    s = run({'text': '자료 뭐 파시나요', 'data': {}, 'claimed_from': 'soonyshop', 'task_id': 't3', 'context_id': 'c3', 'history': []}, kit)
    assert '정보 창구' in s['reply'] and s['state'] == 'input_required', s
