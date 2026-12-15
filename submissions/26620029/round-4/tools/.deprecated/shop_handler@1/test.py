def test(run,kit):
    r=run({'text':'무엇을 추천해 주세요?','claimed_from':'x'},kit)
    assert r.get('defer') is True
    r=run({'text':'환불하고 싶어요','claimed_from':'x'},kit)
    assert r.get('defer') is True
    return 'ok'
