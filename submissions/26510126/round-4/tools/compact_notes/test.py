def test(run,kit):
 r=run({},kit); assert r['file']=='test_notes.md' and r['chars']<=4000 and 'S-40' not in r['text'] and 'u-44a9f6a40130' in r['text']
