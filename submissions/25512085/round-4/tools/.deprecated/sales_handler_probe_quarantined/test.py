def test(run, kit):
    result = run({'text': '테스트', 'data': {}, 'task_id': 'probe-jwt'}, kit)
    assert result['state'] == 'completed'
    assert result['data']['checkout_jwt']
    assert result['data']['unit_id'] == 'probe-unit'
    return {'a2a_jwt_minimal': True}
