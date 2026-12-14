def test(run,kit):
    assert '가격' in run({'text':'계란 얼마예요?'},kit)['reply']
    assert 'checkout' in run({'text':'생수를 한 팩 살게요'},kit)['reply']
    assert '가격' in run({'text':'사과 얼마예요?'},kit)['reply']
    assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True
