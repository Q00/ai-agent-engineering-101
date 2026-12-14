def test(run,kit):
 r=run({'op':'catalog'},kit)
 assert 'status' in r
