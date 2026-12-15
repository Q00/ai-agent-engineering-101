def test(run,kit):
    x=run({'op':'catalog'},kit)
    assert isinstance(x,dict) and 'ok' in x
    y=run({'op':'inventory'},kit)
    assert isinstance(y,dict) and 'ok' in y
