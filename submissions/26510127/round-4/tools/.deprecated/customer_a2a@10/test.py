def test(run,kit):
    r=run({'text':'없는 상품 문의'},kit)
    assert r.get('state')=='completed'
    assert isinstance(r.get('reply'),str)
