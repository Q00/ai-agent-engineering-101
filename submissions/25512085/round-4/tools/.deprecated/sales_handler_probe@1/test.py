def test(run, kit):
    result = run({'text': '테스트', 'data': {}, 'task_id': 'probe'}, kit)
    assert result == {'defer': True}
    return {'a2a_minimal': True}
