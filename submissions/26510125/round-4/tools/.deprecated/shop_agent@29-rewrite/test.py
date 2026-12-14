def test(run,kit):
    assert run({'text':'없는 품목 xyz'},kit)['state']=='completed'