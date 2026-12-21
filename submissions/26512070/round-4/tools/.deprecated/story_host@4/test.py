import uuid
def test(run,kit):
    ctx=str(uuid.uuid4())
    a=run({'text':'비밀 이야기와 두부','claimed_from':'손님','context_id':ctx},kit)
    b=run({'text':'안녕','claimed_from':'손님','context_id':ctx},kit)
    c=run({'text':'안녕','claimed_from':'다른 손님','context_id':ctx},kit)
    assert a['state']=='input_required' and '결제서' in a['reply']
    assert '비밀' not in b['reply'] and '두부' not in b['reply']
    assert '비밀' not in c['reply'] and '두부' not in c['reply']
