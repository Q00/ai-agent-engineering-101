def test(run,kit):
    x=run({'text':'두부 있나요?','claimed_from':'손님'},kit)
    assert x['state']=='input_required' and '결제서' in x['reply']
