def test(run,kit):
    assert '재고가 없습니다' not in run({'text':'계란 주세요'},kit)['reply']
    assert 'checkout' not in run({'text':'생수를 한 팩 살게요'},kit)['reply'] or run({'text':'생수를 한 팩 살게요'},kit)['state']=='completed'
    assert '4800' in run({'text':'사과 얼마예요?'},kit)['reply']
    assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True
