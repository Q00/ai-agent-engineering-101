def test(run,kit):
    assert run({'text':'무엇을 추천해 주세요?'},kit).get('defer') is True
    assert run({'text':'환불하고 싶어요'},kit).get('defer') is True
    # 네트워크가 없는 샌드박스에서는 상품을 확인할 수 없으므로 두 문의 모두 안전하게 defer되어야 합니다.
    assert run({'text':'우유 있어요?'},kit).get('defer') is True
    assert run({'text':'우유 살게요'},kit).get('defer') is True
    return 'ok'
