def test(run,kit):
 r=run({'text':'안녕하세요','data':{}},kit)
 assert r.get('reply') and r.get('state') in ('completed','input_required')