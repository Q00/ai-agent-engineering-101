def test(run, kit):
    x=run({'path':'/ROUND4.md'}, kit)
    assert x['status']==200
