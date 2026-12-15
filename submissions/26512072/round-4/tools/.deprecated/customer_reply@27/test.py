def test(run,kit):
    assert run({'text':'환불 요청'},kit)=={'defer':True}
    assert isinstance(run({'text':'계란 B등급'},kit),dict)
    assert isinstance(run({'text':'다음','history':'계란 결제서입니다 checkout_jwt 취나물 결제서입니다'},kit),dict)