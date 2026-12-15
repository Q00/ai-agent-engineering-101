def test(run,kit):
    assert run({'text':'환불 요청'},kit)=={'defer':True}
    x=run({'text':'찌개용 일반 두부와 애호박'},kit); assert x.get('state')=='input_required' or x.get('defer')
    y=run({'text':'계란과 취나물'},kit); assert y.get('state')=='input_required' or y.get('defer')