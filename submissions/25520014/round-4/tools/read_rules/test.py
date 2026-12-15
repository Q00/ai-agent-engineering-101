def test(run, kit):
    result = run({}, kit)
    assert isinstance(result['text'], str)
    assert isinstance(result['exists'], bool)
