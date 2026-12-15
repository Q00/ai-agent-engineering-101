def test(run,kit):
 r=run({'query':'계란'},kit)
 assert isinstance(r['items'],list)
