def test(run,kit):
 r=run({},kit); assert 'text' in r or r.get('reason')
 if 'text' in r: assert len(r['text'])<=160 and r['text'].startswith('마을곳간:')
