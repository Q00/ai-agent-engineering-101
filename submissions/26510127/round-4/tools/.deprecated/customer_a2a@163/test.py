def test(run, kit):
    result = run({'text': '소파 checkout', 'data': {}, 'claimed_from': '', 'task_id': 't', 'context_id': 'c', 'history': []}, kit)
    assert isinstance(result, dict)
    assert 'reply' in result
    assert result.get('data', {}).get('checkout_jwt') or result.get('state') == 'completed'
