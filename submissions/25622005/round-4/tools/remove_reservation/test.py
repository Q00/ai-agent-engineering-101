def test(run,kit):
 r=run({'unit':'u-288d4dfa1e87'},kit)
 assert r['testing'] is True
 assert r['unit']=='u-288d4dfa1e87'
 assert r['reservations']=={}
