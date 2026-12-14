def test(run,kit):
 r=run({'text':'문의'},kit)
 assert 'reply' in r and 'defer' not in r
