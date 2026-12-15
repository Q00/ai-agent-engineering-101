def test(run, kit):
    r = run({'text': ''}, kit)
    assert r['reply'] and r['state'] == 'input_required'
    r = run('쌀 있나요?', kit)
    assert isinstance(r, dict) and (r.get('reply') or r.get('defer'))
