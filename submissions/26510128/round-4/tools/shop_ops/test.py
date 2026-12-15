def test(run, kit):
    x=run({'op':'chain'},kit)
    assert x['status']==200
