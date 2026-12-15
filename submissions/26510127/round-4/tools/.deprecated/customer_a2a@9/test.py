def test(run,kit):
    r=run({'text':'G000f6cda 재고'},kit)
    assert r.get('state')=='completed'
    assert isinstance(r.get('reply'),str)
