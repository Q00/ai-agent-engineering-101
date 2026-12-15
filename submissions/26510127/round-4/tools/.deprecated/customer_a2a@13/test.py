def test(run, kit):
    r = run({'text':'없는 상품','data':{},'task_id':'t','context_id':'c'}, kit)
    assert 'reply' in r and r.get('state') == 'completed'
