def test(run,kit):
 r=run({'text':'콩나물','claimed_from':'test'},kit)
 assert isinstance(r,dict) and 'reply' in r