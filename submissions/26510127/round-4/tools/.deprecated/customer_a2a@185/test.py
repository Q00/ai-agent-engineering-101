def test(run,kit):
    result=run({'text':'없는 상품'},kit)
    assert isinstance(result,dict)
    assert 'reply' in result