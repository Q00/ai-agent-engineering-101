def test(run, kit):
    result = run({'text': '없는 상품', 'data': {}, 'task_id': 't', 'context_id': 'c'}, kit)
    assert 'reply' in result
    assert result.get('state') in ('completed', 'input_required')
