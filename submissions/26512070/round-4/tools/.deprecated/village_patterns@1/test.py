def test(run,kit):
    x=run({},kit)
    assert x['snapshots']>=0 and x['checks']>=x['correct'] and x['residents']>=0
    assert '구매 증거가 아님' in x['caveat']
