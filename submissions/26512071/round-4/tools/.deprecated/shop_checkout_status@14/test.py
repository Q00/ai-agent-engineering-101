def test(run,kit):
    r=run({'text':'G0026722f 구매합니다','data':{'sku':'G0026722f'},'task_id':'fixture'},kit)
    assert r.get('state')=='rejected'
    assert r.get('reason')=='fixture_only_no_live_io'
