def test(run, kit):
    result=run({'paths':['/api/chain']},kit)
    assert '/api/chain' in result
    assert 'status' in result['/api/chain']
