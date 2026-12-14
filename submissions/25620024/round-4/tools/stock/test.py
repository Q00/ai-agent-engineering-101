def test(run,kit):
 r=run({'op':'inventory'},kit)
 assert 'status' in r
