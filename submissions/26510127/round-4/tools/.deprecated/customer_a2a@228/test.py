def test(run, kit):
    assert kit.testing
    r=run({'text':'없는상품','task_id':'t'},kit)
    assert 'reply' in r
