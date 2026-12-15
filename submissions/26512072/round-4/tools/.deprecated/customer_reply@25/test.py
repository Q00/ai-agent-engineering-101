def test(run,kit):
    assert run({'text':'환불 요청'},kit)=={'defer':True}
    assert run({'text':'계란과 취나물'},kit).get('state')=='input_required'
    assert run({'text':'다음','history':'계란과 취나물'},kit).get('state')=='input_required'
    assert isinstance(run({'text':'계란 B등급'},kit),dict)