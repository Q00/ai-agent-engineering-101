def test(run,kit):
    result=run({'text':'쌀 5kg','dry_run':True},kit)
    assert isinstance(result,dict)
