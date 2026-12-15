def test(run,kit):
 r=run({'correction':True},kit)
 assert '철회' in r['text']
