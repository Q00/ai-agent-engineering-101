def test(run, kit):
    assert kit.testing
    x=run({'text':'소파 사고 싶어요'},kit)
    assert 'reply' in x
    y=run({'text':'없는상품'},kit)
    assert 'reply' in y