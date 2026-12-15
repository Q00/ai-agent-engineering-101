def test(run, kit):
    import json
    out = run({'text':'소파 사고 싶어요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out
    assert kit.testing
