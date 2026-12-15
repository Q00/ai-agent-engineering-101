def test(run, kit):
    assert run({'text':'환불 요청'}, kit) == {'defer':True}
    assert run({'text':'checkout'}, kit) == {'defer':True}
    assert run({'text':42}, kit) == {'defer':True}
