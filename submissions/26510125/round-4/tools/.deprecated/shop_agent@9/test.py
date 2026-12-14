def test(run,kit):
 r=run({'text':'문의'},kit)
 assert isinstance(r,dict) and ('reply' in r or r.get('defer'))
