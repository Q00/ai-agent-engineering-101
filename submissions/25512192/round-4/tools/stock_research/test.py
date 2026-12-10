def test(run,kit):
 x=run({'query':'계란'},kit)
 assert 'inventory' in x and 'matches' in x
