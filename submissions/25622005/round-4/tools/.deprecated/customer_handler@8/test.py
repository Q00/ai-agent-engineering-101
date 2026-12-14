def test(run,kit):
    assert run({'text':'계란 있나요?'},kit)['state']=='input_required'
    assert 'checkout' not in run({'text':'생수는 얼마예요?'},kit)['reply']
    x=run({'text':'생수 B급 주문할게요'},kit); assert x['state']=='completed' and x['data']['claim']=='B'
    assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True
