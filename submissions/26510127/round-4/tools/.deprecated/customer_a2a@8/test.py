def test(run,kit):
    r=run({'text':'G000f6cda 재고'},kit)
    assert r['state']=='completed'
    assert 'G000f6cda' in r['reply']