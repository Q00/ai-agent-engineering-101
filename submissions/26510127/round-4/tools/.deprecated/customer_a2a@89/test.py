def test(run, kit):
    import json
    result=run({'text':'커튼 구매할게요','task_id':'t1'},kit)
    assert isinstance(result,dict)
    assert 'reply' in result
    result2=run({'text':'없는상품'},kit)
    assert 'reply' in result2
