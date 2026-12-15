def test(run,kit):
    x=run({'text':'환불 요청'},kit)
    assert x=={'defer':True}
    x=run({'text':'재고 있나요?'},kit)
    assert x.get('defer') or x.get('state')=='input_required'
