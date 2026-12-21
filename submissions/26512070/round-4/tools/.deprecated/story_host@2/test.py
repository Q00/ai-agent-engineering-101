def test(run,kit):
    a=run({'text':'두부 있나요?','claimed_from':'손님','context_id':'sandbox_story_context'},kit)
    b=run({'text':'내일요','claimed_from':'손님','context_id':'sandbox_story_context'},kit)
    assert a['state']=='input_required' and '결제서' in a['reply'] and '다시' in b['reply']
