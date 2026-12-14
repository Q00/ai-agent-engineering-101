def test(run, kit):
    assert run({'text':'재고 있나요?','claimed_from':'test'}, kit)['text']