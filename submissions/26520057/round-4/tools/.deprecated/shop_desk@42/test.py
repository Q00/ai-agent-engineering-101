def test(run, kit):
    assert run({'text':'테스트','claimed_from':'test'}, kit)['text']