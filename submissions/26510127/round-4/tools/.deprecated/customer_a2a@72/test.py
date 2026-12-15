def test(run, kit):
    result = run({'text': '소파 구매하고 싶어요', 'task_id': 'test-task'}, kit)
    assert result.get('state') == 'completed'
    if result.get('data', {}).get('checkout_jwt'):
        assert result['data']['checkout_jwt']
