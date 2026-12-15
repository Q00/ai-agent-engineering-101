def test(run,kit):
    result=run({'text':'소파','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(result,dict)
    assert 'reply' in result
    if result.get('data'):
        assert result['data'].get('checkout_jwt')
