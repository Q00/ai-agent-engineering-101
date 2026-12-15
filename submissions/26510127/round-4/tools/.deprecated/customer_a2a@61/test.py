def test(run, kit):
    assert kit.testing
    result = run({'text': '없는상품', 'data': {}, 'task_id': 'test-task'}, kit)
    assert '카테고리' in result['reply']
    assert 'checkout_jwt' not in result.get('data', {})