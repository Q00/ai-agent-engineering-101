def test(run,kit):
 r=run({'index':57},kit)
 assert r['isolated'] and 'signed' in r
