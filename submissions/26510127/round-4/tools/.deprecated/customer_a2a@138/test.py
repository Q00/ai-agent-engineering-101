def test(run, kit):
    out=run({'text':'소파 구매할게요'},kit)
    assert isinstance(out,dict)
    assert 'reply' in out or 'data' in out
