import uuid
def test(run,kit):
    ctx=str(uuid.uuid4())
    a=run({'text':'두부 있나요?','claimed_from':'손님','context_id':ctx},kit)
    b=run({'text':'내일요','claimed_from':'손님','context_id':ctx},kit)
    c=run({'text':'안녕','claimed_from':'다른 손님','context_id':ctx},kit)
    assert a['state']=='input_required' and '결제서' in a['reply']
    assert '두부 있나요?' in b['reply'] and '다시' in b['reply']
    assert '두부' not in c['reply']
