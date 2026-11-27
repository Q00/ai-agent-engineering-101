def test(run, kit):
    r = run({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시험손님7', 'task_id': 't1', 'context_id': 'c1', 'history': []}, kit)
    assert isinstance(r, dict) and (r.get('reply') or r.get('defer')), r
    assert '정보 창구' not in str(r.get('reply'))
    s = run({'text': '자료 뭐 파시나요', 'data': {}, 'claimed_from': 'soonyshop', 'task_id': 't2', 'context_id': 'c2', 'history': []}, kit)
    assert '정보 창구' in s['reply'] and s['state'] == 'input_required', s
    f = run({'text': 'tx 0x' + '3' * 64, 'data': {}, 'claimed_from': 'soonyshop', 'task_id': 't3', 'context_id': 'c3', 'history': []}, kit)
    assert 'data' not in f and f['state'] in ('input_required', 'rejected'), f
