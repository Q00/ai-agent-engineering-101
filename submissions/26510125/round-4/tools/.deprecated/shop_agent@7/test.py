def test(run,kit):
 r=run({'text':'문의'},kit)
 assert r.get('defer') or 'reply' in r
