def test(run, kit):
    out=run({'text':'소파 문의','task_id':'t1'},kit)
    assert isinstance(out,dict) and 'reply' in out
    assert kit.testing
    out2=run({'text':'없는상품'},kit)
    assert 'reply' in out2
