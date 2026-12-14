def test(run, kit):
    assert run({'text':'테스트','claimed_from':'테스트'},kit)['text']