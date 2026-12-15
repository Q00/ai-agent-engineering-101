def test(run, kit):
    a=run({'text':'커튼 살게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert a['state'] in ('completed','input_required')