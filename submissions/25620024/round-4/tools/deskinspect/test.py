def test(run, kit):
 r=run({'needle':'def pick_reply'},kit)
 assert 'found' in r and 'test' in r
