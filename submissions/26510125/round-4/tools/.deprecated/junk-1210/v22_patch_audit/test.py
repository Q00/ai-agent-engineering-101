def test(run, kit):
    out=run({}, kit)
    assert out['status']=='audit_ready'
