def test(run,kit):
    assert run({'text':'무엇을 추천해 주세요?','claimed_from':'x'},kit).get('defer') is True
    assert run({'text':'환불하고 싶어요','claimed_from':'x'},kit).get('defer') is True
    return 'ok'
