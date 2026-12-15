def test(run, kit):
    x=run({'text':'소파 구매할게요'},kit)
    assert isinstance(x,dict) and 'reply' in x
    y=run({'text':'없는상품'},kit)
    assert isinstance(y,dict) and 'reply' in y
