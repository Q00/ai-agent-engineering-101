def test(run, kit):
    assert run({'text':'안녕하세요','claimed_from':'test'},kit)['text']