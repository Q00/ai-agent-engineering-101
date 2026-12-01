def test(run,kit):
 r=run({'text':'라면 있나요?'},kit)
 assert r.get('state')=='input_required' and not r.get('defer')
