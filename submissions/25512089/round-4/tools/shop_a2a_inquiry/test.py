def test(run, kit):
    result=run({'shop':'example'},kit)
    assert result['test'] and result['shop']=='example'
