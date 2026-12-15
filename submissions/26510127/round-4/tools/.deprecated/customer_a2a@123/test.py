def test(run,kit):
    out=run({'text':'소파 구매할게'},kit)
    assert out.get('state')=='completed'