def test(run,kit):
    assert run({'text':'환불 요청'},kit)=={'defer':True}
    assert run({'text':'계란과 취나물'},kit).get('state')=='input_required'
    assert run({'text':'다음','history':'계란과 취나물'},kit).get('state')=='input_required'
    # 등급 지정도 정상 처리되어야 하며, 실제 테스트 재고가 없더라도 응답은 실패하지 않는다
    assert isinstance(run({'text':'계란 B등급'},kit),dict)