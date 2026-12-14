def test(run,kit):
    assert run({'text':'계란 있나요?'},kit)['state']=='input_required'
    assert 'checkout' not in run({'text':'생수는 얼마예요?'},kit)['reply']
    assert run({'text':'생수 B급 주문할게요'},kit)['state']=='completed'
    assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True
