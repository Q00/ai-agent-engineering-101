def test(run, kit):
    result = run({'text': '소파 알려주세요', 'data': {}, 'claimed_from': '', 'task_id': 't', 'context_id': 'c', 'history': []}, kit)
    assert result.get('state') == 'completed'
    assert isinstance(result.get('reply'), str)
    assert 'checkout_jwt' not in result.get('data', {})